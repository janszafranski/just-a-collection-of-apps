#!/usr/bin/env python3
"""Is the suite still flat?

Jan, JAN-204, pointing at a dark-mode Zoom screenshot: *"I like the modern look
to the tab bar on the right... and the popup... I really like the totally flat
design as seen in the screencap."* The measured spec is JAN-204's
`flat-design-spec` document; this is what keeps the answer from decaying by the
next feature, which is the argument `tools/check-theme.py` already made for
itself and won.

    tools/check-flat.py             # non-zero if the flat look has slipped
    tools/check-flat.py --live      # also run each app's kit, not just read it
    tools/check-flat.py --counts    # print the ratchet table as it stands
    tools/check-flat.py --ladder    # print the tone ladder on each test palette
    tools/check-flat.py --write     # stamp the flat chrome kit into the apps

Two different jobs, because the look has two different kinds of rule.

**The kit, checked exactly.** `KIT` below is the one source of truth for
`flat_step()`, the three radius tokens and `flat_list()`. The apps are seven
standalone single-file programs -- the installers copy one .py each, and the
font classifier at the top of every one of them is already a verbatim shared
block -- so the kit travels the same way: one copy per app, and `--write` stamps
it in rather than it being hand-pasted seven times the way the Buy Me a Coffee
address was (`check-coffee-link.py`, and the 404 that check exists because of).
A drifted copy is a fault here and names the app.

**The sweep, ratcheted.** The rest of the spec -- the chrome gradients, the
bevels, the 45 panel outlines, the nine radii -- landed over steps 1-6, so
`REMAINING` is now a table of zeroes. It stays a two-way ratchet: a number that
goes **up** is a new site and fails, and a number that goes **down** fails too,
with the line to edit, so a budget cannot quietly rust at a figure nobody has
re-read. `APPLIED` is the same ratchet pointing the other way -- how many
surfaces go through each part of the kit -- and may only grow, because a surface
that stops going through the kit is a surface that has gone back to drawing its
own chrome.

**The ladder, measured.** Tone is the only thing separating surfaces here, so
`REFERENCE_PALETTES` x `LADDER_RUNGS` is checked in CIE L* under `--live` and
printed by `--ladder`, on both arms of the Appearance control and on the
`surfaceContainer`-less fallback as well as on what the desktop resolves.

**The bottom of the range, floored.** A relative ladder has nothing to be
relative to at L* 0, and a scheme carrying only `background` resolves Window to
pure #000000: the first rung there is +4.32 dL*, the thinnest in the table, and
the whole of the chrome ends up inside the bottom L* 12 of the range -- which is
what Jan photographed and called a black band (JAN-471). So the ladder's base is
floored at `LADDER_MIN_LSTAR` and the rungs are counted off that base, which
lifts the surfaces together and keeps their 6% spacing. The floor is the one
absolute lightness in the look, it is deliberately below the Zoom screenshot's
own L* 7.07, and `--live` asserts both halves of it: the dark end clears the
floor, and no scheme already above the floor moves at all.

**The desk, measured against the document.** The desk is the one surface whose
job is to be told apart from something that is not chrome at all -- the page it
holds -- so it gets a row of its own, against the paper (`DESK_MIN_DL`) and
against the window (`LADDER_MIN_DL`). That pair used to be the one pair nothing
looked at, which is how JAN-217 happened: the rungs on the light fixture all
measured clear of each other while the desk and the page were the same colour.

**The menu bar, under the style that takes it.** The one surface the suite does
not get the last word on. `darkly` -- Jan's style, via `QT_QPA_PLATFORMTHEME=kde`
-- puts a per-widget palette on the bar `QMainWindow` builds, and a per-widget
palette beats the application's, so his menu bar was a fixed `#1d2027` in both
schemes (JAN-218). Nothing static could see it: the suite never set a menu bar
colour, so there was no source to read, and under Fusion the same bar follows the
palette perfectly. `--live` therefore checks it twice -- once against a hostile
palette installed by hand, which needs no style's cooperation, and once with
`darkly` really loaded (`live_menubar`), which says out loud when the style it
was looking for is not on the machine.

**What is deliberately not checked.** Documents. The gradient tool, object
fills, reflections, feathering, the colour picker's ramps, title cards, video
effects, the audio meter, paper, the letterbox, swatches: 30 of the suite's 39
`QLinearGradient` sites are a document feature and exactly 3 are chrome. A
gradient tool that cannot draw a gradient is a bug, not a flat design, so the
gradient rule here names its three sites and ignores every other one -- the same
shape as `check-theme.py`'s ALLOWED list, and for the same reason.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Every app that has chrome. drawartist is an empty shim and page_assets.py /
#: page_templates.py are data modules, so neither carries the kit.
APPS = [
    "collectionofapps",
    "digitalartist",
    "draw",
    "movie",
    "pagecreator",
    "paint",
    "webcreator",
]

BEGIN = "# --- flat chrome kit -- generated by tools/check-flat.py --write ----------------"
END = "# --- end flat chrome kit ------------------------------------------------------"

# =============================================================================
# The kit. Change it here and run --write; there is nowhere else to change it.
#
# It takes its own imports under private names so that it is the same text in
# all seven apps regardless of what each one happens to import at the top --
# the font classifier block does the same, for the same reason.
# =============================================================================
KIT = '''\
# The flat look, in palette roles (JAN-204/JAN-205; the measured spec is JAN-204's
# `flat-design-spec`). Jan liked a flat tab bar and a flat popup in a screenshot of
# his Zoom. Two things about that screenshot are worth keeping straight:
#
#   * it is dark because Jan's *Zoom* is dark, and flat does not mean dark. His
#     desktop scheme is catppuccin mocha, but a Qt app in his session gets Fusion
#     grey: the one setting Qt consults -- portal `org.freedesktop.appearance
#     color-scheme` -- says "no preference", so cfa119f's palette() references all
#     resolve to grey. Filling the palette from the real scheme is JAN-206. Either
#     way flat is theme-agnostic, and flat is the part that is work.
#   * surfaces in it are told apart by tone alone -- four solid fills, no gradient,
#     no border, no shadow anywhere in the ladder.
#
# So every tone here is a *relative* step off the live palette, taken in the
# direction of the text colour: lighter on a dark scheme, darker on Jan's light
# one. Never a literal, which is what `tools/check-theme.py` is watching for.
from PySide6.QtCore import (QEvent as _FQEvent, QObject as _FQObject,
                            QSize as _FQSize, Qt as _FQt)
from PySide6.QtGui import (QColor as _FQColor, QIcon as _FQIcon,
                           QPainter as _FQPainter, QPalette as _FQPalette,
                           QPen as _FQPen, QPixmap as _FQPixmap)
from PySide6.QtWidgets import (QAbstractScrollArea as _FQScrollArea,
                               QApplication as _FQApp,
                               QDockWidget as _FQDock, QFrame as _FQFrame,
                               QHBoxLayout as _FQHBox, QMenu as _FQMenu,
                               QSizePolicy as _FQSizePolicy,
                               QToolButton as _FQToolButton,
                               QWidget as _FQWidget)

#: Three radii and no others. Flush for anything full-bleed -- panels, docks, list
#: rows, bars; card for what sits on top of something -- cards, fields, bubbles,
#: menus, buttons; pill for pills and avatars. The suite had nine.
#:
#: These three and the two scroll-bar numbers below are no longer only ours. They
#: are `spec/shared-metrics.json`, one table committed byte-identical to this
#: repository, `graphicartist` and `pagedesigner` (JAN-871), and this scale is the
#: one the other two adopted: a control was 6 here, 3 in PAGEdesigner and 4 in
#: GRAPHICartist, and a dialog 6, 6 and 8, so the same button was three shapes
#: across three applications Jan runs side by side. None of the five moved here.
#: `tools/check-metrics.py` fails a value below that disagrees with the table, and
#: `--ga DIR --pd DIR` fails when the three copies of it are not the same bytes.
FLAT_R_FLUSH = 0
FLAT_R_CARD = 6
FLAT_R_PILL = 999
#: A glass panel's corner (JAN-1134, PAGEdesigner's `kCardRadius`). Glass only:
#: in solid mode nothing is drawn with it.
FLAT_GLASS_CARD_R = 10

#: How wide a scroll bar is, measured off the screenshot's own (`flat_scroll`).
#: This is the room reserved for it, and never what is painted at rest.
FLAT_SCROLL_W = 8

#: How much of that width is left either side of the handle while nothing is
#: pointing at the bar, so what shows is a hairline rather than a bar. Taken off
#: the *bar's* padding and not the handle's margin: Qt will not carry a
#: widget-level `:hover` through to a sub-control (`QScrollBar:hover::handle` is
#: not a selector it honours), and `QScrollBar::handle:hover` only fires with the
#: pointer inside the handle itself -- a 4px target that nothing hits on purpose.
#: Padding on the bar rule shrinks the groove the handle is laid out in, and the
#: bar's own hover, which fires anywhere over its full width, drops it again.
FLAT_SCROLL_INSET = 2

#: The handle at rest, then: a line. The bar's extent never changes, so growing
#: the handle on hover reflows nothing.
FLAT_SCROLL_REST = FLAT_SCROLL_W - 2 * FLAT_SCROLL_INSET

#: How much air a single line of text gets above and below it in the chrome -- a
#: list row, a column header, a tab. Jan, on JAN-252 at 16:50 on 5 December, on a
#: 3440x1440 screen: *"the text (especially on the right tab) look a bit cramped
#: at my resolution... add a bit of liner spacing."*
#:
#: One token for all three, because they had drifted to 6px, 4px and 5px for no
#: reason anybody wrote down, and a row and a tab are the same thing stood on its
#: side (R4) -- so they should breathe the same. Bump this and every stacked line
#: in all seven apps moves together; nudging one panel is what it exists to stop.
#:
#: It has to be padding, and `line-height` is the trap: Qt's stylesheet parser
#: accepts the property and then silently ignores it, so that spelling would read
#: as done in the diff and change nothing on screen. Measured, JAN-353 -- at 9pt
#: Sans a row went 34px -> 38px and a tab 29px -> 35px on this bump, which is the
#: evidence that padding is the lever and `line-height` is not.
FLAT_ROW_PAD_V = 8


def flat_pill(px):
    """`FLAT_R_PILL` as Qt will actually draw it on a box `px` across.

    The token is 999 because that is the CSS idiom -- a browser clamps an
    over-large radius to half the box and gives you a pill. **Qt does not
    clamp: it drops the rounding entirely.** Measured on a 24px button, a
    radius of 12 rounds and 13 is already a square corner, so every `999px`
    pill in the suite is currently drawing as a rectangle. The token keeps its
    meaning -- "as round as this box goes" -- and this is where that meaning is
    turned into a number Qt honours.

    So a pill in the suite's chrome is this call and never the token spelt out.
    The four literal `999px` in app sheets went through here on JAN-216 -- the
    launcher's two window buttons off their fixed 20px, its row badge off the
    height the badge actually comes out, DIGITALartist's slider groove and
    handle off the geometry stated beside them -- and a sheet that cannot call a
    function became an f-string, which is what those sheets did.
    `check-flat.py` fails a bare 999 in an app sheet now, so the next one cannot
    go in unnoticed.

    The generated site CSS in WEBcreator and PAGEdesigner keeps its 999px and is
    right to: that is read by a browser, which does clamp. Flatten the window,
    never the work (spec R10).
    """
    return min(FLAT_R_PILL, max(0, int(px) // 2))


#: One tone-step, as a fraction of the way from a surface to its text colour. 6%
#: is what the screenshot measured between its panel body and its panel header.
FLAT_TONE_STEP = 0.06


def flat_step(base, n=1, toward=None):
    """`n` tone-steps from `base` toward the text colour.

    On a dark theme that lightens; on a light one it darkens. The direction is
    read off the live palette, so this follows a theme *change* the way a
    palette() reference in a stylesheet does.

    A negative `n` steps away from the text colour instead. That direction has no
    headroom of its own near either end of the range, which is the whole of
    JAN-208 and JAN-217: off mocha's `background` of pure #000000 a -1 step
    clamped and handed the base back (desk and panel one field at dL* 0.00), and
    off a near-white window a -1 step has 13/255 to move in and lands on the
    paper (dL* 0.00 again, at the other end). So a bare -1 step is **not** the
    desk any more -- `flat_desk_colour` picks the direction off the document and
    the distance off `FLAT_DESK_MIN_DL`, and this function is just the ruler it
    measures with. The ladder's own rungs are 0, 1 and 2, counted off
    `flat_ladder_base` rather than off the window itself; the workings for all of
    it are `check-flat.py --ladder`.
    """
    col = _FQColor(base)
    if not n:
        return col
    end = _FQColor(toward if toward is not None
                   else _FQApp.palette().color(_FQPalette.WindowText))
    t = n * FLAT_TONE_STEP
    def mix(a, b):
        return max(0, min(255, int(round(a + t * (b - a)))))
    return _FQColor(mix(col.red(), end.red()), mix(col.green(), end.green()),
                    mix(col.blue(), end.blue()), col.alpha())


def flat_tone(n=1, base=None, toward=None):
    """`flat_step` as '#rrggbb', to drop into an f-string stylesheet.

    Qt cannot do arithmetic on palette() inside a stylesheet, so a computed tone
    has to be resolved to a string -- which means the sheet has to be set again
    when the scheme changes. `flat_restyle` is how that is arranged. Resolving a
    tone into a sheet without it leaves one surface that keeps the old colour
    after a wallpaper change, which is the whole fault cfa119f was fixing.

    With no `base`, the rungs are counted off `flat_ladder_base` -- the window
    floored at the dark end (JAN-471) -- and not off the raw window colour. Every
    ladder surface in the kit resolves its tone through here, which is what makes
    that floor lift the whole ladder at once instead of one surface off it.
    """
    if base is None:
        base = flat_ladder_base()
    return flat_step(base, n, toward).name()


#: The rung every chrome *bar* wears, and the one name all of them wear it by.
#:
#: JAN-535, carrying JAN-509's decisions across from PAGEdesigner. Three of the
#: things Jan asked for there are one decision, not three:
#:
#:   * *"make the icon bars darker grey"* -- the bars moved L3 -> L2, measured
#:     `#363636` -> `#282828` on his own scheme;
#:   * *"the block headings: Assets, Pages, Character, colour etc should also be
#:     the same grey"*;
#:   * *"make the first line match the grey borders"* -- the hint line under the
#:     canvas.
#:
#: So there is a grey that chrome bars wear, and everything that **is** a bar
#: wears it: a toolbar, a ruler, a block heading, the hint line at the base, and
#: a list that lives inside a toolbar rather than in a panel. It is one token and
#: not five matching numbers on purpose -- in PAGEdesigner the bars and the
#: borders inside a dock are literally the same token, so they cannot drift apart
#: one commit at a time, and five numbers that happen to agree today is how that
#: drift starts.
#:
#: **It is a rung and not a colour.** L2 resolves to `#262626` on Jan's scheme
#: against the `#282828` PAGEdesigner measured, because this ladder is counted
#: off a floored window (FLAT_LADDER_MIN_LSTAR) and PAGEdesigner's is not. The
#: rung is the decision; the byte is what the scheme makes of it, and on a light
#: scheme the same rung is a light grey.
#:
#: What it replaced here was *not* a grey at all. `flat_toolbar` defaulted to the
#: desk rung, which is what the Zoom screenshot measures -- its toolbar and its
#: stage are both `#050505`. That reading was right about the screenshot and
#: wrong about Jan: on his own scheme it put every icon bar in the suite at
#: `#0e0e0e` against a `#0d0d0d` window, one byte apart and invisible. A bar you
#: cannot see is not a flat bar, it is a missing one.
FLAT_BAR_LEVEL = 2


def flat_bar_tone():
    """The grey a chrome bar wears, as '#rrggbb'. See `FLAT_BAR_LEVEL`."""
    return flat_tone(FLAT_BAR_LEVEL - 1)


def flat_lstar(col):
    """CIE L* of a colour: 0 for black, 100 for white.

    Every separation in this look is stated in L* rather than in sRGB, because
    sRGB is not linear in lightness and the ends of the range are where that
    stops being a detail: 13/255 off black is dL* 3.6 and the same 13/255 off
    white is dL* 0.5. A desk that is "one step darker" is therefore a desk you
    can see at one end of the range and a desk you cannot at the other, which is
    JAN-208 and JAN-217 in one sentence.

    `check-flat.py` keeps its own copy of this formula rather than importing
    this one, so the guard is not measuring with the ruler it is checking.
    """
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    c = _FQColor(col)
    y = 0.2126 * lin(c.red()) + 0.7152 * lin(c.green()) + 0.0722 * lin(c.blue())
    return 116 * (y ** (1 / 3)) - 16 if y > 0.008856 else 903.3 * y


def flat_dl(a, b):
    """How far apart two colours are in CIE L*. See `flat_lstar`."""
    return abs(flat_lstar(a) - flat_lstar(b))


#: The lowest CIE L* the bottom rung of the ladder is allowed to sit at, and the
#: one absolute lightness in a look that is otherwise entirely relative (JAN-471).
#:
#: A relative ladder has nothing to be relative *to* at L* 0. The step is 6% of
#: the way from the surface to the text, so the room a step has is proportional to
#: the distance left, and sRGB is at its least linear right at black: off a pure
#: #000000 window -- which a scheme carrying only `background` still resolves to,
#: and which Jan runs -- the first rung is +4.32 dL*, the thinnest first rung any
#: reference palette gets (every other one is 4.25 light, 5.00 to 6.94 dark). It
#: clears `FLAT_TONE_MIN_DL`, so nothing here is broken by the look's own floor;
#: it is simply the whole of the chrome crowded into the bottom L* 12 of the
#: range, which is what Jan photographed and called a black band.
#:
#: 6.0 is the smaller of the two figures measured on JAN-471, and the smaller was
#: taken deliberately: it is under the L* 7.07 of the Zoom dark screenshot the
#: whole look was measured off, so the reference image's own tone does not move
#: and every earlier judgement against it stays comparable. What it moves is only
#: the schemes darker than that screenshot -- mocha 3.64 -> 9.26, mocha with
#: `surfaceContainer` deleted 2.74 -> 7.74, the light fixture's Dark arm
#: 5.41 -> 11.39, pure black 0.00 -> 11.76. All five *light* reference palettes
#: come out byte-identical, because none of them can enter the clamp.
FLAT_LADDER_MIN_LSTAR = 6.0

#: How many tone-steps the ladder's base may take to clear FLAT_LADDER_MIN_LSTAR.
#: One is enough on every dark reference palette; pure black takes two, and a
#: low-contrast near-black scheme (grey text on black) takes three. Four is the
#: whole ladder and one more, as for the desk -- and a scheme that cannot clear
#: L* 6 inside four steps is a scheme whose text is nearly the colour of its
#: window, where no amount of stepping buys a visible surface.
FLAT_LADDER_MAX_LIFT = 4


def flat_source_palette(w=None):
    """The palette `w` is sitting in -- not the one its own chrome wrote into it.

    `flat_ladder_base` and `flat_desk_colour` both work a tone out from a widget's
    palette, and a widget wearing one of this kit's sheets is not sitting in its
    palette any more: Qt's stylesheet machinery writes a sheet's own colours into
    the widget's palette when it polishes it, so `w.palette().color(Window)` comes
    back as the fill the last sheet painted. Work the next tone out from that and
    it is computed off itself -- the same colour for ever, whatever the scheme
    does. That is JAN-751, measured on GRAPHICartist's canvas desk: one
    permanently stale QScrollArea, every switch, which did not clear on the next
    event-loop turn either because nothing was wrong with the *event*.

    So the answer is the application's palette, and a widget's own is taken only
    when it is a palette somebody *set* -- `resolveMask()` non-zero with no sheet
    on the widget to have written it. That is the dialog-with-its-own-desk case
    these two functions take a widget for in the first place, and it is the only
    case a widget's palette is worth more than the application's here.

    The second half of why, measured the same day: a child widget's palette is
    **stale inside the turn the scheme changed in**. Propagating the application
    palette down the tree is itself the posted PaletteChange, so during
    `theme_repolish` -- which runs in that same turn, deliberately -- every
    non-top-level widget still reports the *previous* colours, and the first walk
    this function was written as (nearest ancestor with no sheet of its own) duly
    resolved the previous scheme's desk and looked correct doing it. Only
    `_FQApp.palette()` is current at that point, which is the whole reason the
    rest of the kit reads it.
    """
    while w is not None:
        try:
            if w.palette().resolveMask() and not w.styleSheet():
                return w.palette()          # set deliberately, not by a sheet
            w = w.parentWidget()
        except RuntimeError:                # deleted underneath us
            break
    return _FQApp.palette()


def flat_ladder_base(w=None):
    """The tone the ladder's rungs are counted off: the window, floored at black.

    Every ladder surface in the kit -- panel body, list, header, card, tabs,
    toolbar, scroll handle -- resolves its fill through `flat_tone`, which counts
    its steps from here. So this is the one place the dark end of the range can be
    answered, and answering it here is what makes the fix a *ladder* fix: the base
    moves and the rungs move with it, keeping the 6% spacing they were designed
    with (+5.38..+6.42 dL* on the palettes this moves, against the +4.25..+6.94
    the untouched ones get). Lifting one surface instead -- a header taken from
    `flat_tone(level - 1)` to `flat_tone(level + 1)`, which is the shape JAN-471
    started as -- trebles that one gap and makes that surface the odd one out,
    on the light schemes as much as the dark.

    The window itself is **not** repainted: Qt fills it from the palette, and the
    palette is the desktop's business (JAN-206). On a near-black scheme the chrome
    therefore reads as lifted off the window rather than flush with it, which is
    the intended result -- a panel you can see the edge of is the complaint being
    answered -- and on every scheme above the floor nothing changes at all.

    The desk is not counted off this either, and that is not an oversight: it is
    derived from the document it holds rather than from the ladder
    (`flat_desk_colour`), so mocha's desk is still the scheme's own #000000 that
    JAN-208 settled. Flooring the ladder widens the gap between the desk and the
    panel beside it (mocha 3.64 -> 9.26 dL*) and closes none: the narrowest that
    pair gets on any reference palette is 4.25, printed per palette by
    `check-flat.py --ladder`.

    `w` is the widget being painted, so the base comes off the palette that widget
    is sitting in, and `flat_source_palette` is what "sitting in" means once the
    widget is wearing a sheet of its own (JAN-751). Same reason `flat_desk_colour`
    takes a widget.
    """
    pal = flat_source_palette(w)
    window = pal.color(_FQPalette.Window)
    if flat_lstar(window) >= FLAT_LADDER_MIN_LSTAR:
        return window                       # which is every light scheme, exactly
    text = pal.color(_FQPalette.WindowText)
    lifted = window
    for n in range(1, FLAT_LADDER_MAX_LIFT + 1):
        lifted = flat_step(window, n, text)
        if flat_lstar(lifted) >= FLAT_LADDER_MIN_LSTAR:
            break
    # Either it cleared the floor, or four steps is as far as the ladder goes and
    # this is the best of a scheme whose text is nearly its window; `--ladder`
    # names the palette in that case rather than this guessing further.
    return lifted


#: The document surface the desk is derived against. A page is white because
#: paper is -- `check-theme.py` names the same literal from the other side, as
#: the one colour in the suite that is deliberately not a palette role.
#:
#: It is named here because the desk cannot be worked out without it: the desk's
#: whole job is to be told apart from the page it holds, and on PAINTcanvas and
#: GRAPHICartist the desk is the *only* thing that tells them apart -- neither
#: draws a line round the page. A surface whose document is not white says so
#: with `flat_desk(paper=...)`; MOVIEeditor's letterbox is the black case.
FLAT_PAPER = '#ffffff'

#: Minimum CIE L* between two chrome surfaces that meet along an edge. 2.0 is
#: about where a step across a large flat field stops being visible; it is
#: `check-flat.py`'s LADDER_MIN_DL, repeated here because the desk now has to
#: satisfy it while it is being worked out rather than only be measured against
#: it afterwards.
FLAT_TONE_MIN_DL = 2.0

#: Minimum CIE L* between the desk and the paper on it -- the page edge.
#:
#: Four times FLAT_TONE_MIN_DL, and argued rather than picked (JAN-217). 2.0 is
#: the right floor for two chrome surfaces sharing one edge, which can be hunted
#: for if it matters. The page edge is not that: it is the boundary of the work,
#: on the largest flat field in the window, read at a glance and usually at the
#: far edge of the viewport, and it is the only separation the document gets.
#:
#: The number comes off the desk this replaced. `window().darker(104..112)`, the
#: pre-flat spelling, measured dL* 7.2 to 16.0 against white paper across the
#: five light reference palettes -- 8.71 and 14.73 on Fusion grey, which is what
#: the suite actually shipped on for years with nobody complaining about the page
#: edge. 8.0 is the bottom of that band. The dark side is not the constraint: it
#: gets 97.9 to 100.0, because a black desk under a white page is as far apart as
#: two surfaces get.
#:
#: And it is cheap. One tone-step clears it on every reference palette (8.55 at
#: worst, on the light fixture with `surfaceContainer` deleted), so the floor
#: only ever bites where the window is within a step of the paper -- which is
#: precisely the case that was broken.
FLAT_DESK_MIN_DL = 8.0

#: How many tone-steps the desk may take to clear FLAT_DESK_MIN_DL. One is
#: enough on every reference palette; a pure-white window takes two. Four is the
#: whole ladder and one more, and a scheme that cannot clear the floor inside
#: four steps is a scheme whose text is nearly the colour of its paper.
FLAT_DESK_MAX_STEPS = 4


def flat_desk_colour(w=None, paper=None):
    """The desk a document floats on, as a QColor.

    One function instead of the `window().darker(104..130)` the suite used to
    spell this with, which was wrong twice over once the palette became real
    (measured, JAN-208). On Jan's scheme a Window of #0d0d0d sends every factor
    from 104 to 112 to the same #0c0c0c -- dL* 0.31, a desk you cannot see --
    because `darker()` scales HSV value, and near black there is almost nothing
    to scale. And it is direction-blind: on a light scheme it steps *toward* the
    text colour, the same side as the header, so the desk read as an elevated
    surface rather than the thing everything else sits on.

    `flat_step(-1)` -- "away from the text" -- fixed the dark end and broke the
    light one in the same way, which is JAN-217. On Jan's Light override the
    window is #f2f2f2, so there are 13/255 below it, the step clamps to #ffffff,
    and the desk *is* the page: dL* 0.00, no edge at all. A genuinely light
    scheme is quieter and no safer -- the light fixture landed at dL* 2.16 and
    the same fixture with `surfaceContainer` deleted at 0.49.

    So the document is the constraint, not the window:

      * **Direction.** Away from the paper. On a dark scheme the paper and the
        text are both above the window, so away from the paper is away from the
        text and this is byte-for-byte what JAN-208 settled -- mocha still gets
        #000000, the scheme's own `background`. On a light scheme the paper is
        above the window and the text below it, so away from the paper is
        *toward* the text: a light scheme gets a desk darker than its panel, the
        way a dark scheme gets one blacker. One rule, both polarities, and the
        rule is about the page rather than about the palette's polarity.
      * **Distance.** As many tone-steps as it takes to clear `FLAT_DESK_MIN_DL`
        off the paper, and never fewer than one -- the desk is still a rung off
        the window it sits in, `FLAT_TONE_MIN_DL` at least. The smallest number
        that satisfies both is what it takes, which is why nothing on the dark
        side moves: one step there already clears the floor by 90-odd.
      * **No room either way.** If away from the paper leaves no visible step off
        the window at all -- a window of pure #000000, which a scheme carrying
        only `background` still resolves to -- the other direction is taken
        instead. A desk slightly lighter than a pure-black panel is not the
        relationship the screenshot has, but it is an edge, and the alternative
        is the one field JAN-208 was about.

    On a light scheme the one step this lands on is also the L2 header/card tone.
    That is allowed and not an accident of rounding: the desk is derived from the
    document and is not a rung of the panel ladder, and the panel rungs never meet
    it -- every `flat_card` and `flat_header` in the suite sits on a panel, and
    every `flat_desk` surface holds a page, a canvas, a cut-out or a preview. The
    gaps are printed per palette by `--ladder` so the day one of them does meet,
    the number is already on the page.

    The day came for one surface, knowingly: JAN-743 moved `flat_menubar` onto the
    chrome-bar rung because Jan asked for the menu bar in the ruler's grey, and in
    DIGITALartist the canvas is directly under that bar. So on a light scheme that
    one pair is flush. It is one token to move back, named in `flat_menubar`.

    `w` is the widget being painted, so the tone comes off the palette that
    widget is sitting in rather than the application's. A dialog given its own
    palette gets its own desk, which is the same reason `flat_step` reads `toward`
    off a palette instead of taking a constant. Through `flat_source_palette`,
    because the desk is the one surface that resolves its own fill back out of its
    own sheet otherwise, and so never moved again (JAN-751). `paper` overrides
    `FLAT_PAPER` for a document that is not a white page.
    """
    pal = flat_source_palette(w)
    window = pal.color(_FQPalette.Window)
    text = pal.color(_FQPalette.WindowText)
    page = _FQColor(paper if paper is not None else FLAT_PAPER)
    # Which way is away from the page? A step toward the text goes the wrong way
    # exactly when the text and the page are the same side of the window.
    same_side = ((flat_lstar(text) - flat_lstar(window))
                 * (flat_lstar(page) - flat_lstar(window))) > 0
    away = -1 if same_side else 1
    for sign in (away, -away):
        for n in range(1, FLAT_DESK_MAX_STEPS + 1):
            desk = flat_step(window, sign * n, text)
            if (flat_dl(desk, window) >= FLAT_TONE_MIN_DL
                    and flat_dl(desk, page) >= FLAT_DESK_MIN_DL):
                return desk
    # Neither way clears both floors, so there is no desk to be had off this
    # palette. Hand back the one step away from the paper -- the best of a bad
    # scheme -- and let `check-flat.py --ladder` name the palette.
    return flat_step(window, away, text)


#: The WCAG 2.1 contrast floor a label or an icon has to clear against the fill
#: it is drawn on. 4.5 is the AA figure for text, and an icon in these windows is
#: held to it rather than to the 3.0 WCAG allows a graphical object: a tool rail
#: carries no text at all, so the icon *is* the label.
FLAT_INK_MIN_CONTRAST = 4.5


def flat_contrast(a, b):
    """WCAG 2.1 contrast ratio between two colours, 1.0 (same) to 21.0.

    The kit's own copy, beside `flat_lstar` and for the same reason: a rule here
    must not be measured with a ruler that lives in another block. `L*` answers
    "how far apart", this answers "does it read" -- and the two disagree exactly
    where it matters. On the mirrored dark fixture's accent #595992, L* puts
    #000000 further away than #e5e1e7 while the ratios are 3.27 and 4.97, so the
    lightness answer picks the unreadable ink.
    """
    def y(col):
        c = _FQColor(col)
        def lin(v):
            v /= 255.0
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        return (0.2126 * lin(c.red()) + 0.7152 * lin(c.green())
                + 0.0722 * lin(c.blue()))
    lo, hi = sorted((y(a), y(b)))
    return (hi + 0.05) / (lo + 0.05)


#: How far *below* the bar it is cut into a checked plate may sit (JAN-889).
#:
#: A checked toggle used to be filled with the scheme's `Highlight` straight
#: through. On a scheme whose highlight is far darker than its own chrome that
#: paints a saturated plate *under* the bar with a pale glyph knocked out of it,
#: and at a 16px glyph in a 28px button the plate is the mark a person sees: Jan,
#: twice on 20 December, *"the black boxes in the white tabs is still a
#: problem"*. PAGEdesigner's JAN-886 is the same fault in the Qt build and
#: `Flat::PlateMaxDrop` is the same rule.
#:
#: Three times `FLAT_DESK_MIN_DL`, and measured in this suite rather than taken
#: from the other build. The two arms that carry the fault measure the plate
#: **49.6 and 50.8 L* below the bar** (the light fixture as published, and the
#: dark fixture under the Light override -- which is what Jan's own light mode
#: is); a plate tinted until it clears `FLAT_DESK_MIN_DL` off both the bar and
#: the window lands 8 to 12 below it. So the ceiling has roughly a factor of two
#: either side of it and is not fitted to the fix. That it comes out at the same
#: 24.0 as PAGEdesigner's is not a copy: both are three times the same page-edge
#: floor, which is the point -- the floor has to mean one thing in both builds.
#:
#: **One-sided, and that is the whole of it.** The same fixtures' other arms put
#: the plate 62.8 and 64.9 L* *above* their bar and read correctly -- a pale chip
#: carrying full-ink glyph is what dark mode has always done and what Jan
#: accepted on JAN-883. A light chip in a dark field is lit; a dark block in a
#: light field is a hole. There is no symmetric ceiling here because there is no
#: symmetric fault, and inventing one would undo the half that works. Note too
#: that this figure and `FLAT_DESK_MIN_DL` point the same way and must not be
#: confused: a plate has to be **at least** `FLAT_DESK_MIN_DL` off the bar to
#: read as checked at all, and **at most** this far off it to read as a lift of
#: the bar rather than a hole through it. Between them is where it lives.
FLAT_PLATE_MAX_DROP = 3 * FLAT_DESK_MIN_DL

#: How many tone-steps a tinted plate may take out from the ladder's base toward
#: the accent. Twice the ladder, which is as far as a *tint* can go and still be
#: one: at 48% of the way to the accent what is on the control is the accent, and
#: the plate is the block again. Both fixtures clear `FLAT_DESK_MIN_DL` off the
#: two surfaces a checked tool actually sits on well inside it -- the light
#: fixture at four steps, the mirrored dark fixture at four.
FLAT_PLATE_MAX_STEPS = 8


def flat_plate_colour(w=None):
    """What a checked control is filled with, as a QColor.

    The scheme's own `Highlight` wherever it can carry a plate, byte for byte --
    which is every scheme whose highlight is at or above its chrome, so no dark
    scheme moves at all. Where it cannot, a **tint** of that same highlight
    instead: counted out from the ladder's base, the construction a selected row
    already uses, until it clears `FLAT_DESK_MIN_DL` off both surfaces a checked
    tool sits on -- the chrome bar it is cut into, and the window behind it --
    and no further than leaves the window's own ink readable on it.

    So the fill is either the accent or a rung toward the accent, never a colour
    this function invents, and `FLAT_PLATE_MAX_DROP` carries the argument for
    where the line between those two is.

    `w` is the widget being painted, through `flat_source_palette` for the reason
    `flat_desk_colour` reads it that way: a checked tool wearing this kit's sheet
    has the sheet's own colours in its palette, so the next tone has to come off
    the palette it is *sitting in*.
    """
    pal = flat_source_palette(w)
    highlight = pal.color(_FQPalette.Highlight)
    ink = pal.color(_FQPalette.WindowText)
    base = flat_ladder_base(w)
    # The chrome bar is the deepest surface a checked tool is cut into; the
    # window is the shallowest. Clearing both clears every rung between them.
    bar = flat_step(base, FLAT_BAR_LEVEL - 1, ink)
    if flat_lstar(bar) - flat_lstar(highlight) <= FLAT_PLATE_MAX_DROP:
        return highlight
    # At least one rung, unconditionally: a checked control the exact colour of
    # the bar it sits in is not checked. Beyond that, as far as it takes to read
    # as a plate and no further than the ink can follow.
    tint = flat_step(base, 1, highlight)
    for n in range(2, FLAT_PLATE_MAX_STEPS + 1):
        if (flat_dl(tint, base) >= FLAT_DESK_MIN_DL
                and flat_dl(tint, bar) >= FLAT_DESK_MIN_DL):
            break
        rung = flat_step(base, n, highlight)
        if flat_contrast(rung, ink) < FLAT_INK_MIN_CONTRAST:
            break
        tint = rung
    return tint


def flat_plate_ink(plate=None, w=None):
    """The ink that reads on `plate`: the window's own, or the scheme's pair.

    Offered both and the fill decides, by contrast ratio, so a scheme that gets
    its own `Highlight`/`HighlightedText` pair wrong is still readable and a
    scheme that gets it right keeps it. There is no polarity test here and no
    second branch: once `flat_plate_colour` has kept the fill off the far side of
    the bar, a tinted plate is near the window and the window's ink is simply
    what wins -- the same answer "it is a light theme, so use dark ink" would
    have given, reached by measuring, which is why it is still right on the dark
    schemes where that guess is wrong.
    """
    pal = flat_source_palette(w)
    fill = _FQColor(plate) if plate is not None else flat_plate_colour(w)
    window_ink = pal.color(_FQPalette.WindowText)
    scheme_ink = pal.color(_FQPalette.HighlightedText)
    return (scheme_ink if flat_contrast(fill, scheme_ink)
            > flat_contrast(fill, window_ink) else window_ink)


class _FlatRestyler(_FQObject):
    """Re-runs a widget's recorded restyle when the desktop scheme changes.

    The restyle belongs to `target`, which is not always the object the filter is
    watching: a widget can be structurally deaf to the scheme change that
    concerns it, and then the event has to be heard somewhere else on its behalf
    (`flat_restyle`'s `anchor`, and JAN-218 for the one widget that needs it).
    """

    def __init__(self, target):
        super().__init__(target)             # parented to it, so it lives as long
        self._target = target

    def eventFilter(self, obj, ev):
        if ev.type() in (_FQEvent.PaletteChange, _FQEvent.ApplicationPaletteChange):
            fn = getattr(self._target, '_flat_restyle', None)
            if fn is not None:
                fn()
        return False


#: Glass (JAN-1138). Empty, and never touched by anything in this kit, in solid
#: mode -- which is every app that does not carry the glass kit
#: (`tools/check-flat.py`'s GLASS), and every one that does until its window is
#: really being frosted. The glass kit fills it: `window` is the one main window
#: wearing glass, `layers` the rgba() of each glass layer in the current theme,
#: (or a function returning them), and `gen` moves on every change so
#: `flat_restyle` builds every sheet again. `popups` is True while the desktop
#: frosts the pop-ups too (JAN-1157), and only ever with `window` set. `tail`,
#: when set, returns the glass window's own rules, which `flat_restyle` keeps on
#: the end of whatever sheet it gives that window, so setting the window's sheet
#: while it is being built does not drop them and cost a restyle later.
_FLAT_GLASS = {'gen': 0, 'window': None, 'layers': {}, 'popups': False, 'tail': None}


def flat_glass(w, layer):
    """The glass layer `layer` as a stylesheet colour, or None for solid.

    None unless `w` sits in the window wearing glass. Dialogs, menus, pop-ups and
    floating panels are windows of their own, so they answer None and stay solid,
    which is what the glass rules ask for. 'clear' is a surface that paints
    nothing of its own over the glass sheet.
    """
    win = _FLAT_GLASS['window']
    if win is None or w is None:
        return None
    try:
        if w.window() is not win:
            return None
    except RuntimeError:
        return None
    layers = _FLAT_GLASS['layers']
    if callable(layers):                    # worked out on demand, for the scheme in force
        layers = layers()
    return layers.get(layer, 'transparent')


def flat_glass_popup(layer):
    """A pop-up's glass layer as a stylesheet colour, or None for solid (JAN-1157).

    'popup' is the fill, 'popup-text' and 'popup-faint' its ink. None unless the
    main window wears glass *and* the desktop frosts pop-ups as well, which is
    one switch for every pop-up of every app, so it asks for no widget: a menu
    is frosted the same way whichever window it opens from.
    """
    if not _FLAT_GLASS['popups'] or _FLAT_GLASS['window'] is None:
        return None
    layers = _FLAT_GLASS['layers']
    if callable(layers):
        layers = layers()
    return layers.get(layer)


def flat_glass_colour(w, layer):
    """`flat_glass` as a QColor, for a surface that paints itself; None for solid.

    'desk-own' is the desk for a surface that paints it with
    `CompositionMode_Source`, replacing the sheet under it, rather than over it.
    """
    v = flat_glass(w, layer)
    if v is None:
        return None
    if not v.startswith('rgba('):
        return _FQColor(0, 0, 0, 0)
    r, g, b, a = (int(x) for x in v[5:-1].split(','))
    return _FQColor(r, g, b, a)


def flat_restyle(w, build, anchor=None):
    """Set `build(w)` as w's stylesheet now, and again after every scheme change.

    Setting a stylesheet re-resolves the widget's palette, so Qt answers it with a
    PaletteChange of its own -- which is the event this is listening for. Hence
    the remembered scheme: a restyle only happens when the colours the sheet was
    built from have actually moved, which also makes the handler free to run on
    every palette event the widget sees rather than only the interesting ones.

    Calling this again on the same widget swaps the sheet and keeps the one
    filter, so a widget whose sheet depends on something other than the palette
    -- a storyboard card that is selected or not -- can re-state it as often as
    it likes without stacking up an event filter per restatement.

    A `build` that returns None sets nothing on `w`: the widget is then only the
    anchor the scheme change is heard on, and the sheet it built has gone
    somewhere else. `flat_scroll` is the one caller that wants that, because its
    sheet belongs to the application and not to any one window; `flat_menubar`
    wants it because the order the two things it sets go on in matters.

    `anchor` is a second widget to listen on, for a `w` that cannot hear the
    change itself. Measured on JAN-218: Qt delivers ApplicationPaletteChange to
    *top-level* widgets only, and the PaletteChange that reaches the rest is sent
    because their resolved palette moved -- so a widget carrying an explicitly
    set palette, which by definition does not move, is told nothing at all. One
    filter object installed on two hosts rather than two filters, so the
    "restating a sheet does not stack a restyler" guarantee above still holds.

    **A widget wearing a sheet is one of those explicitly-palette'd widgets**, and
    that is the half of JAN-218 nobody had measured until JAN-751. Qt's stylesheet
    machinery writes the sheet's own colours into the widget's palette when it
    polishes it -- a bare `QTabBar{background:#1a1a1a}` came back with a resolve
    mask of 0x180800c0400602 -- so the resolved palette of *every* styled widget
    in the suite stops moving, and Qt therefore tells it nothing at all. Measured:
    across one `app.setPalette()` a styled QTabBar heard zero palette events while
    a plain QLabel beside it heard PaletteChange and the window above it heard
    both. So this filter does not fire on a scheme change for most of the kit's
    surfaces, and `theme_repolish` driving them is not an optimisation but the
    only thing that repaints them.

    It also means a `build` must not work a tone out from `w.palette()`: that
    palette is the one its own last sheet wrote, so the tone would be computed off
    the tone it computed last time and would never move again. Measured on
    DRAWmaster's canvas desk, which was one permanently stale QScrollArea per
    switch. `flat_source_palette` is where a build goes for the palette the widget
    is actually sitting in, and `flat_desk_colour` and `flat_ladder_base` both go
    through it.

    (Dropping the sheet before the build, so that Qt restores the pre-sheet
    palette first, is the obvious alternative and is not available: Qt re-polishes
    the whole subtree inside setStyleSheet, so clearing a panel's sheet re-enters
    the restyle of the list inside it, and the launcher's file pane took the heap
    out -- `corrupted double-linked list`, core dumped -- on the second switch.)

    `busy` still guards the re-entry, because setting the sheet below is itself
    what wakes this filter on the widgets that can still hear it.
    """
    state = getattr(w, '_flat_state', None)
    if state is None:
        state = w._flat_state = {'colours': None, 'busy': False, 'build': build}
    else:
        state['build'] = build
        state['colours'] = None             # a different sheet, so build it again

    def apply():
        pal = _FQApp.palette()
        colours = (pal.color(_FQPalette.Window).rgb(),
                   pal.color(_FQPalette.WindowText).rgb(), _FLAT_GLASS['gen'])
        if state['busy'] or colours == state['colours']:
            return
        state['busy'] = True
        try:
            state['colours'] = colours
            sheet = state['build'](w)
            if sheet is not None:
                if _FLAT_GLASS['tail'] is not None and w is _FLAT_GLASS['window']:
                    sheet += _FLAT_GLASS['tail']()
                w.setStyleSheet(sheet)
        finally:
            state['busy'] = False

    w._flat_restyle = apply
    if getattr(w, '_flat_restyler', None) is None:
        w._flat_restyler = _FlatRestyler(w)  # parented to w so it outlives this call
        w.installEventFilter(w._flat_restyler)
        if anchor is not None and anchor is not w:
            anchor.installEventFilter(w._flat_restyler)
    apply()


def _flat_id(w, fallback):
    """An id selector for `w`, naming it `fallback` if it has no name yet.

    A sheet that has to style both a surface and the controls on it cannot be a
    bare declaration list -- Qt takes a sheet with no selector as a declaration
    block for the widget and then has nowhere to hang `QToolButton:hover`. So
    these helpers address the widget by id, which is what the apps already do
    for the panels they name (`#assetpanel`, `#pod`). The widget's own name wins
    when it has one, so an app-wide sheet keyed on it keeps working.
    """
    name = w.objectName()
    if not name:
        name = fallback
        w.setObjectName(name)
    return name


def flat_desk(w, extra='', paper=None):
    """Paint `w` as the desk, and keep it painted across scheme changes.

    The stage a page or a canvas floats on. It used to be `palette(mid)`, which
    was always a borrowed role -- Mid is the suite's hairline colour, 45 panel
    outlines deep -- and once the palette carried Jan's real scheme it was a
    borrowed role pointing the wrong way: `outlineVariant` is L* 30.1 against a
    panel at L* 3.6, so the stage came out a mid grey 26 L* *lighter* than the
    dock beside it, where the screenshot has it darker. Mid keeps its hairline
    job (JAN-208 ratified that); the desk gets the rung that was made for it.

    A stylesheet rather than a paintEvent because these are scroll areas, whose
    viewport is Qt's to draw; `flat_desk_colour` is the same tone for the widgets
    that do paint themselves. `extra` is appended as further rules, as in
    `flat_list`. `paper` is the colour of the document this desk is holding, for
    the one that is not a white page.
    """
    def sheet(v):
        desk = flat_glass(v, 'desk') or flat_desk_colour(v, paper).name()
        if isinstance(v, _FQScrollArea):
            return (f'QAbstractScrollArea{{background:{desk};border:none;'
                    f'border-radius:{FLAT_R_FLUSH}px;}}' + extra)
        return f'background:{desk};' + extra

    flat_restyle(w, sheet)
    return w


def flat_list(w, level=1, extra=''):
    """Make an item view one unbroken fill. This is the headline of the flat look.

    A vertical scan down the participant list in Jan's screenshot returned exactly
    one colour for its whole length: no frame, no dividers, no zebra striping, no
    per-row box -- eight rows, one fill. Hover and selection are tone lifts off
    that same fill rather than an outline, an accent bar or a left stripe, which
    is the other half of why it reads flat.

    `level` says where the view sits on the tone ladder: 1 for a view filling a
    panel body (the common case), 2 for one inside a card or a popup. `extra` is
    appended to the sheet for a view that needs a little more -- an icon grid's
    item margin, say -- and is the only thing a caller should be adding.

    **A view that lives inside a toolbar is `FLAT_BAR_LEVEL`** (JAN-535 item 7).
    PAGEdesigner's empty Colour Scheme gallery is a `QListWidget` and took the
    field tone, which drew 855x24 of near-black across the end of its third icon
    bar. The rule it broke is the one worth keeping: a token names a *kind of
    surface*, and the kind is decided by what the thing sits in, not by what
    class it is. No view in these seven apps is in a toolbar today -- measured,
    not assumed: every `addWidget` on a bar is a button, a label, a spin or a
    combo -- so this is here to be read before the first one is.
    """
    try:
        w.setFrameShape(_FQFrame.NoFrame)
    except AttributeError:
        pass
    for off in ('setAlternatingRowColors', 'setShowGrid'):
        try:
            getattr(w, off)(False)
        except AttributeError:
            pass                            # not every view has the zebra or a grid
    try:
        w.setTextElideMode(_FQt.ElideNone)  # the whole label, not truncated to a '...'
    except (AttributeError, TypeError):
        pass

    def sheet(view):
        body = flat_tone(level - 1)
        hover = flat_tone(level)
        chosen = flat_tone(level + 1)
        if flat_glass(view, 'field'):       # a list on glass is a field on its card
            body, hover, chosen = (flat_glass(view, 'field'), flat_glass(view, 'tab'),
                                   flat_glass(view, 'tab-selected'))
        return (
            f'QAbstractScrollArea{{background:{body};border:none;}}'
            f'QAbstractItemView{{background:{body};border:none;outline:none;'
            f'border-radius:{FLAT_R_FLUSH}px;}}'
            f'QAbstractItemView::item{{padding:{FLAT_ROW_PAD_V}px 8px;'
            f'min-height:22px;}}'
            f'QAbstractItemView::item:hover{{background:{hover};}}'
            f'QAbstractItemView::item:selected{{background:{chosen};'
            f'color:palette(text);}}'
            f'QAbstractItemView::item:selected:active{{background:{chosen};'
            f'color:palette(text);}}'
            f'QHeaderView::section{{background:{body};color:palette(text);'
            f'border:none;padding:{FLAT_ROW_PAD_V}px 6px;}}'
            + extra)

    flat_restyle(w, sheet)
    return w


def flat_toolbar(w, level=FLAT_BAR_LEVEL, labels=None, extra=''):
    """A toolbar with no chrome until it is touched, and its labels under its icons.

    The bottom bar in Jan's screenshot -- Audio, Video, Chat, Participants,
    React, Share -- is icon above label with *no* button chrome at all at rest:
    the fill appears on hover and nowhere else (spec R6/R7, section 2.5).

    **The bar itself is `FLAT_BAR_LEVEL`, and was the desk rung until JAN-535.**
    The desk rung is what the screenshot measures -- its toolbar and its stage
    are both `#050505` -- and that is a true reading of a screenshot that has one
    bar in it, across the bottom, with the stage above it. This suite is not that
    window: it has three rows of icons at the top, a tool rail down the side and
    a bar inside several panels, and on Jan's own scheme the desk rung put every
    one of them at `#0e0e0e` against a `#0d0d0d` window. He has now said
    *"make the icon bars darker grey"* about the same arrangement in
    PAGEdesigner, where it was legible and he still wanted it a definite tone
    rather than a near-match. Here it was never legible at all.

    `level` is still a parameter, because a caller that genuinely is the
    screenshot's one-bar case can say so -- but nothing in the suite is, and
    `check-flat.py` fails an app that passes one, so the seven apps cannot drift
    apart a bar at a time.

    Separators become space rather than a line, for the same reason rows in
    `flat_list` have none.

    One deliberate difference from `flat_list`: a *checked* tool is filled with
    the scheme's highlight rather than taking a tone step. A selected row is
    which row you are looking at and tone says that well; a checked tool is the
    mode the whole app is in, and "which brush am I holding" has to survive being
    glanced at.

    **Through `flat_plate_colour` and not `palette(highlight)` (JAN-889).** The
    role was going into the sheet straight, and on a scheme whose highlight is
    far below its own chrome that paints a block under the bar rather than a chip
    lifted out of it -- Jan's "black boxes in the white tabs". The function keeps
    the highlight byte for byte wherever it can carry a plate, so nothing on a
    dark scheme moves; `FLAT_PLATE_MAX_DROP` is where the line is and why. The
    ink comes from `flat_plate_ink` for the same reason, which is the pair this
    sheet used to name as `palette(highlighted-text)` and now measures.

    `labels` of True turns on icon-above-label, False forces icon-only, None
    leaves whatever the bar was built with -- a vertical tool rail of 20 glyphs
    is not the screenshot's bottom bar and does not want its labels spelt out.
    """
    if labels is not None:
        w.setToolButtonStyle(_FQt.ToolButtonTextUnderIcon if labels
                             else _FQt.ToolButtonIconOnly)

    def sheet(bar):
        body = flat_glass(bar, 'clear') or flat_tone(level - 1)
        hover = flat_glass(bar, 'tab-selected') or flat_tone(level)
        plate = flat_plate_colour(bar)
        plate_ink = flat_plate_ink(plate, bar)
        return (
            f'QToolBar{{background:{body};border:none;spacing:2px;padding:3px;}}'
            f'QToolBar::separator{{background:transparent;width:9px;height:9px;'
            f'margin:0 2px;}}'
            f'QToolBar QToolButton{{background:transparent;border:none;'
            f'border-radius:{FLAT_R_CARD}px;padding:4px 7px;'
            f'color:palette(window-text);}}'
            f'QToolBar QToolButton:hover{{background:{hover};}}'
            f'QToolBar QToolButton:checked,QToolBar QToolButton:pressed{{'
            f'background:{plate.name()};color:{plate_ink.name()};}}'
            f'QToolBar QToolButton::menu-indicator{{width:0;}}'
            + extra)

    flat_restyle(w, sheet)
    return w


def flat_hint(w, extra=''):
    """The line of hint and readout at the base of the window, as a chrome bar.

    JAN-535 item 6. Jan, on PAGEdesigner's two rows at the base: *"make the first
    line match the grey borders"*. The first line is the one directly under the
    canvas that says what the pointer would do, and *the grey borders* is the
    grey the icon bars wear -- so this is `FLAT_BAR_LEVEL` and not a tone of its
    own. PAGEdesigner has a second row under it and that one stays on the window
    tone, because two rows in the same grey is one row again; the six apps here
    that have a status bar have exactly one row, which is the first one.

    **And no line above it.** The seam a status bar draws along its own top edge
    is the fault Jan pointed at last on 12 December -- *"remove the black row
    across the base of the window, directly above text there"* -- measured at 2
    rows of `#000000` across the full width of his window, between a grey hint
    bar and the status bar's own text. An edge drawn in the one colour neither
    surface beside it is wearing is a row he can see; the tone step is the edge.

    `QStatusBar::item` is zeroed for the same reason: Qt will otherwise draw a
    frame round each permanent widget, which is 45 panel outlines' worth of the
    same idea in miniature.
    """
    name = _flat_id(w, 'flathint')

    def sheet(bar):
        body = flat_glass(bar, 'clear') or flat_bar_tone()
        hover = flat_glass(bar, 'tab-selected') or flat_tone(FLAT_BAR_LEVEL)
        return (
            f'#{name}{{background:{body};border:none;'
            f'border-radius:{FLAT_R_FLUSH}px;}}'
            f'#{name}::item{{border:none;}}'
            f'#{name} QLabel{{background:transparent;}}'
            f'#{name} QToolButton{{background:transparent;border:none;'
            f'border-radius:{FLAT_R_CARD}px;padding:2px 6px;'
            f'color:palette(window-text);}}'
            f'#{name} QToolButton:hover{{background:{hover};}}'
            + extra)

    flat_restyle(w, sheet)
    return w


#: The roles a menu bar and its drop-downs are actually drawn with: the fill, the
#: titles on it, and the accent behind an open menu. Base, Button, Text and
#: ButtonText are deliberately not here -- Qt's stylesheet machinery writes those
#: from a sheet's own `background` and `color`, so they legitimately differ from
#: the application's and comparing them would make `_FlatBarPalette` below think
#: the bar was adrift every time it looked.
_FLAT_BAR_ROLES = (_FQPalette.Window, _FQPalette.WindowText,
                   _FQPalette.Highlight, _FQPalette.HighlightedText)


class _FlatBarPalette(_FQObject):
    """Keeps a menu bar's palette the application's, however often it is taken.

    A menu bar's palette is not something you set, it is something you have to
    keep, and there are two things taking it (JAN-218):

      * the **style**, which polishes its own palette onto the bar whenever Qt
        asks it to -- that is the fault itself, and `darkly` does it with a whole
        palette (fill, ink and accent) rather than one role;
      * Qt's **stylesheet machinery**, which saves the bar's palette before it
        applies a sheet and puts the saved copy back before applying the next
        one. The copy it saved is the style's, and the restore lands *after* the
        setPalette in `flat_menubar` rather than before it.

    The second one is why this exists. Ordering alone nearly works -- the sheet
    states the fill and the ink, and Qt writes a sheet's own colours back into
    the palette, so Window and WindowText come out right whatever happens. The
    accent does not: Highlight reverts to `darkly`'s `#b0d281` on whichever
    restyle the restore happens to land on, and *which* restyle that is varies
    run to run. Measured without this class, `--live` on the seven apps failed on
    four, then three, then four again, a different set each time. A race is not
    something to order around; it is something to notice and undo.

    So: re-state the palette on every palette event the bar sees, and do nothing
    when the four roles that matter already agree. The `busy` flag makes it
    bounded rather than merely convergent -- the PaletteChange this handler's own
    setPalette provokes is ignored, so even a style that never agrees costs one
    setPalette per event and not a recursion.
    """

    def __init__(self, bar):
        super().__init__(bar)               # parented to it, so it lives as long
        self._busy = False

    def eventFilter(self, obj, ev):
        if (ev.type() in (_FQEvent.PaletteChange, _FQEvent.ApplicationPaletteChange)
                and not self._busy):
            self._busy = True
            try:
                want = _FQApp.palette()
                if any(obj.palette().color(grp, role) != want.color(grp, role)
                       for grp in (_FQPalette.Active, _FQPalette.Inactive,
                                   _FQPalette.Disabled)
                       for role in _FLAT_BAR_ROLES):
                    obj.setPalette(want)
            finally:
                self._busy = False
        return False


def flat_menubar(w, level=FLAT_BAR_LEVEL, extra=''):
    """The window's menu bar, on the ladder and following the scheme (JAN-218).

    The one piece of chrome in the suite a third-party Qt style will take off
    you. Jan's style is `darkly` (via `QT_QPA_PLATFORMTHEME=kde`), and it
    polishes a **palette of its own** onto the bar `QMainWindow` builds -- a
    whole palette, not one role -- which beats the application's. Measured on his
    installed build, in both schemes alike: `#1d2027` fill, `#c2c6d6` text,
    `#b0d281` highlight. So in Light it was a near-black bar across the top of a
    near-white window (dL* 83.3), and in either scheme the accent behind an open
    menu was a green that is nowhere in his lavender scheme. Under Fusion the
    same bar follows the application palette correctly, which is why no offscreen
    render the suite ever shot caught it; `QMenuBar(parent)` is fine either way.

    Two things to put back, and the order is load-bearing, which is the whole
    reason this is a kit function and not a line in a sheet:

      * **The sheet paints it.** Handing the bar the application palette back
        fixes the *number* and not the pixel: `darkly` does not read the palette
        for this bar's background, and went on painting `#1d2027` with the
        palette corrected under it (measured both ways on JAN-218). So the fill
        is stated, off the ladder, and the ink with it -- Qt writes a sheet's own
        `background` and `color` back into the widget's palette, which is the
        other half of why those two roles then read correctly.
      * **The palette carries the rest.** The highlight behind an open menu,
        disabled text, and the palette the drop-downs inherit once the bar has
        one of its own. A sheet cannot say those without spelling out a colour
        per role. This is the half DIGITALartist's hand-written
        `QMenuBar{{background:palette(window)}}` did not have: that rule did fix
        its fill -- `palette(...)` in a sheet resolves against the application
        palette wherever the sheet is set, measured on all three placements -- and
        left its menus on `darkly`'s green.
      * **Sheet first, then palette, and then keep it.** Qt's stylesheet
        machinery saves the bar's palette before it applies a sheet and puts the
        saved copy back before applying the next one -- and the copy it saved is
        the style's. Order matters (palette first and the restore undoes it
        outright) and is not sufficient (the restore is a race the accent loses
        intermittently), so `build` does both itself in that order and
        `_FlatBarPalette` puts the palette back whenever it drifts. `build`
        returning None is the sheet-goes-somewhere-else case `flat_restyle`
        documents.

    **The bar and its pulldowns are one surface, and it is `FLAT_BAR_LEVEL`**
    (JAN-743). Jan, in light mode: *"menu bar should be same colour as its
    pulldowns: same grey as the highlighted ruler"*, and of WEBcreator, *"the
    menu bar (in light view) and its pulldowns should be dk grey (as in PAGE)"*.
    That names a colour this kit already has: the ruler is a chrome bar and wears
    `flat_bar_tone()`, as the toolbars, the block headings and the hint line do.
    So the menu bar wears it too, and the drop-downs with it -- one token, three
    clauses of his answered at once, and nothing for a fourth surface to drift
    from. On his Light override the bar moves `#f2f2f2` -> `#e5e5e5`, which is
    the ruler beneath it byte-for-byte.

    `level` was 1 -- the window's own rung -- until then, for a reason worth
    keeping on the page because this trades it away knowingly. On every light
    palette in `check-flat.py`'s table the L2 tone is *byte-for-byte* the desk,
    because a light scheme's desk steps toward the text to get away from white
    paper (JAN-217), and DIGITALartist's canvas is the central widget directly
    under this bar. So in light mode that one app now has its menu bar flush
    with the desk below it. Jan asked for the grey by name against a window where
    the ruler, not the desk, is what the bar meets; the rung is the one token to
    move if he wants the old reading back.

    Since JAN-471 the window's own rung is the *floored* window
    (`flat_ladder_base`), so on a near-black scheme this bar is a shade above the
    window Qt paints behind it rather than flush with it.

    The pulldowns are stated here and not left to the palette, for the reason the
    fill above is: a QMenu built by `menuBar().addMenu()` is a child of the bar,
    so the bar's sheet reaches it, and stating it is the only thing `darkly`
    cannot paint over. Their selected row takes the scheme's highlight *with*
    `highlighted-text` on it -- JAN-743 again, the dark-over-dark half: an ink
    left at `window-text` is unreadable on a highlight fill in the polarity the
    scheme did not design it for.

    Every colour in the sheet is resolved from the application palette here and
    none of them is written as `palette(...)`, which is not a style choice: Qt
    resolves a `palette()` reference when the *sheet* is parsed, against the
    palette the widget has at that moment -- and at that moment this bar is still
    wearing the one `darkly` polished onto it. A `palette(highlight)` in this one
    sheet would therefore resolve to the style's green, which is the fault
    JAN-218 is about; `flat_restyle` is what keeps the resolved values current.
    """
    def build(bar):
        pal = _FQApp.palette()
        body = flat_tone(level - 1)
        hover = flat_tone(level)
        ink = pal.color(_FQPalette.WindowText).name()
        sel = pal.color(_FQPalette.Highlight).name()
        sel_ink = pal.color(_FQPalette.HighlightedText).name()
        # On glass the bar paints nothing. Its pulldowns wear glass only where
        # the desktop frosts pop-ups too (JAN-1157); the chosen row stays the
        # scheme's highlight with its own ink either way.
        bar_body = flat_glass(bar, 'clear') or body
        bar_hover = flat_glass(bar, 'tab-selected') or hover
        menu_body = flat_glass_popup('popup') or body
        menu_ink = flat_glass_popup('popup-text') or ink
        menu_faint = (flat_glass_popup('popup-faint')
                      or pal.color(_FQPalette.Disabled, _FQPalette.WindowText).name())
        bar.setStyleSheet(
            f'QMenuBar{{background:{bar_body};color:{ink};border:none;'
            f'border-radius:{FLAT_R_FLUSH}px;}}'
            f'QMenuBar::item{{background:transparent;color:{ink};border:none;'
            f'border-radius:{FLAT_R_CARD}px;padding:4px 9px;}}'
            f'QMenuBar::item:selected,QMenuBar::item:pressed{{'
            f'background:{bar_hover};}}'
            f'QMenu{{background:{menu_body};color:{menu_ink};border:none;'
            f'border-radius:{FLAT_R_CARD}px;padding:4px;}}'
            f'QMenu::item{{background:transparent;color:{menu_ink};border:none;'
            f'border-radius:{FLAT_R_CARD}px;padding:4px 9px;}}'
            f'QMenu::item:selected{{background:{sel};color:{sel_ink};}}'
            f'QMenu::item:disabled{{color:{menu_faint};}}'
            f'QMenu::separator{{background:transparent;height:6px;}}'
            + extra)
        bar.setPalette(pal)
        return None                         # already set, and in that order

    flat_restyle(w, build, w.window())
    if getattr(w, '_flat_bar_palette', None) is None:
        w._flat_bar_palette = _FlatBarPalette(w)
        w.installEventFilter(w._flat_bar_palette)
    return w


def flat_tabs(w, level=1, extra=''):
    """A tab bar as one unbroken fill -- the "tab bar on the right" Jan pointed at.

    It is the same thing as a list and gets the same treatment: no base line
    under it, no box round a tab, hover and current are tone lifts off the fill
    (spec R6 and section 2.3). Qt's own tab chrome -- the frame, the raised
    shoulder, the base line that outlives `setDrawBase(False)` on some styles --
    is what makes a docked panel stack look like a filing cabinet.
    """
    try:
        w.setDrawBase(False)
    except AttributeError:
        pass

    def sheet(bar):
        body = flat_tone(level - 1)
        hover = flat_tone(level)
        chosen = flat_tone(level + 1)
        if flat_glass(bar, 'clear'):
            body, hover, chosen = ('transparent', flat_glass(bar, 'tab'),
                                   flat_glass(bar, 'tab-selected'))
        return (
            f'QTabBar{{background:{body};border:none;}}'
            f'QTabBar::tab{{background:transparent;border:none;margin:1px;'
            f'border-radius:{FLAT_R_CARD}px;padding:{FLAT_ROW_PAD_V}px 9px;'
            f'color:palette(window-text);}}'
            f'QTabBar::tab:hover{{background:{hover};}}'
            f'QTabBar::tab:selected{{background:{chosen};color:palette(text);}}'
            + extra)

    flat_restyle(w, sheet)
    return w


def flat_header(w, level=FLAT_BAR_LEVEL, extra=''):
    """A panel header as a flat strip: title left, bare glyphs right (spec R8).

    One tone step up from the panel it titles and *no rule under it* -- the step
    is what separates them, which is the whole of section 2.1. The glyph buttons
    are chromeless until hovered, as on the screenshot's panel header.

    The rung is `FLAT_BAR_LEVEL` rather than a 2 of its own, and that is JAN-535
    item 5 rather than tidying: Jan asked for the block headings to be *the same
    grey* as the bars, so they have to be the same token. Two literal 2s agree
    until one of them is changed, which is the drift this suite has had before --
    the row padding was 6, 4 and 5 px in three places for no reason anybody wrote
    down (`FLAT_ROW_PAD_V`).

    A heading that is **not** routed through here keeps the panel's own
    background, which is the fault Jan photographed in PAGEdesigner: a block
    heading in the dock's own colour is a gap with words in it.
    """
    name = _flat_id(w, 'flathdr')

    def sheet(hdr):
        body = flat_glass(hdr, 'clear') or flat_tone(level - 1)
        hover = flat_glass(hdr, 'tab-selected') or flat_tone(level)
        return (
            f'#{name}{{background:{body};border:none;'
            f'border-radius:{FLAT_R_FLUSH}px;}}'
            f'#{name} QLabel{{background:transparent;}}'
            f'#{name} QToolButton,#{name} QPushButton{{background:transparent;'
            f'border:none;border-radius:{FLAT_R_CARD}px;padding:2px 6px;'
            f'color:palette(window-text);}}'
            f'#{name} QToolButton:hover,#{name} QPushButton:hover{{'
            f'background:{hover};}}'
            + extra)

    flat_restyle(w, sheet)
    return w


def flat_block_head(w, extra=''):
    """A block/group heading inside a panel: the bars' grey, full width, one row.

    JAN-535 item 5. Jan, 12 December, on PAGEdesigner: *"the block headings:
    Assets, Pages, Character, colour etc should also be the same grey"*. These
    are the headings that name a group of things inside a dock -- Christmas and
    Easter over the stickers, Layer mask over the mask controls, Clip Art /
    Samples over the vectors -- and in six of the seven apps they were a bare
    `QLabel` with a `font-weight` on it, which leaves them wearing whatever is
    behind them. A heading in the panel's own background colour is a gap with
    words in it.

    Three things come with being a heading and not a bold label, and all three
    are the launcher's Recent/Filelist pair argued once instead of seven times:

      * the strip is the **full width** of the panel, because a header that
        stopped at the end of its own word would read as a label with a box
        round it rather than as the strip R8 asks for;
      * it is one row deep, on `FLAT_ROW_PAD_V`, so every stacked line in the
        suite still breathes the same (JAN-353);
      * the ink is `palette(text)` and not `placeholder-text`. Half of these
        were drawn in the placeholder role, which is the role for *absent* text;
        on the bars' grey that is a heading that reads as disabled.
    """
    name = _flat_id(w, 'flatblockhead')
    try:
        w.setSizePolicy(_FQSizePolicy.Expanding, _FQSizePolicy.Fixed)
    except AttributeError:
        pass
    return flat_header(w, extra=(f'#{name}{{font-weight:600;color:palette(text);'
                                 f'padding:{FLAT_ROW_PAD_V}px 8px;}}' + extra))


def flat_card(w, level=3, extra=''):
    """A surface that sits on another surface: a card, a popup, a preview pane.

    A tone step and a card radius instead of the `1px solid palette(mid)` box
    the suite drew 45 times (spec R2/R3/R5). `level` 3 is the rung a field or a
    preview sits on -- what `palette(base)` used to be spelled as -- and 2 is a
    card on a panel.
    """
    try:
        w.setFrameShape(_FQFrame.NoFrame)
    except AttributeError:
        pass                                # not every surface is a QFrame
    name = _flat_id(w, 'flatcard')

    def sheet(card):
        body = flat_glass(card, 'field') or flat_tone(level - 1)
        return (f'#{name}{{background:{body};border:none;'
                f'border-radius:{FLAT_R_CARD}px;}}' + extra)

    flat_restyle(w, sheet)
    return w


def flat_swatch(w, colour=None, ink=False, extra=''):
    """A swatch: a button or a plate showing the colour it *is*.

    The one thing in this look that keeps a line round it, and the reason the
    rule is "no outlines in chrome" rather than "no outlines". A swatch is a
    document colour and not a surface (spec R10), it has to read against white
    paper and against a white window alike, and tone cannot do that job because
    the tone is the data. `check-theme.py` makes the same exception for the same
    reason -- "a swatch is the colour it is" -- and this is where the suite's
    eleven hand-spelt versions of it now live.

    `colour` of None leaves whatever fill the widget had; empty means "no
    colour", drawn as the bare hairline. `ink` is for a swatch with a word on it
    -- Fill, Line -- where the text colour is not a theme colour either: it is
    black or white depending on how dark the swatch under it is, which is the
    one place in the suite where a literal #fff is the right answer.
    """
    fill = ''
    col = None
    if colour is not None:
        col = _FQColor(colour)
        fill = f'background:{col.name()};' if col.isValid() else 'background:transparent;'
    if ink and col is not None and col.isValid():
        extra = f'color:{"#ffffff" if col.lightness() < 140 else "#000000"};' + extra
    w.setStyleSheet(f'{fill}border:1px solid palette(mid);'
                    f'border-radius:{FLAT_R_CARD}px;' + extra)
    return w


def flat_scroll(w, level=1, extra=''):
    """Scroll bars as a line and not a box -- every one in the app, at once.

    Jan, 4 December, on the finished sweep: *"I dont like the scroll bars...
    these should not be boxes (very old) but a flat line."* He is right and it
    is this look's own omission: everything else went through the kit, and the
    scroll bars did not, so six of the seven apps were still being handed
    Fusion's -- a grooved track with a line round it and a stepper button at
    each end, which is a box with arrows on and is indeed very old.

    Measured off the same screenshot as the rest of the look, on the popup's own
    list (x 2012..2019, y 120..351):

        width   8px of room, reserved whatever is drawn in it
        handle  4px of that at rest and the full 8 while the pointer is over the
                bar -- Jan, 5 December, on all three code bases at once: *"The
                scroll bars throughout the new apps seems too wide. Make them
                narrower (possibly practically just lines that grow when hovered
                over)."* The 8px handle the screenshot was measured at is the
                hovered one now, and the resting one is the line he asked for
        colour  #4f5265 on a body of #282a36 -- 0.19 to 0.25 of the way to the
                text colour, so three tone steps, and four for the lift
        caps    rounded at half the resting width: a pill, not a rectangle
        track   #292c3c against that same #282a36. dL* 0.70, under this look's
                own 2.0 visibility floor -- so the track is not drawn at all,
                and what is left is a line
        ends    no stepper buttons, and no border anywhere

    `w` is only the anchor. The sheet goes on the *application*, so it reaches
    every scroll bar in every window, dialog, popup and combo drop-down rather
    than one subtree -- and that is the point rather than a convenience. Nobody
    adds a scroll bar on purpose: it arrives with whatever scroll area a feature
    needed, three years after the look was agreed, and a rule that has to be
    remembered at each one is a rule that will be missed. This is the only
    application-wide sheet in the suite, which is also why it styles exactly one
    widget class and nothing else: anything broader would be reaching into
    windows it has never seen.

    The main window is the anchor by convention -- it is alive for as long as
    the sheet is, and it is a shown widget, which is what `flat_restyle` needs
    to hear the scheme change on.
    """
    def sheet(anchor):
        line = flat_tone(level + 2)
        lift = flat_tone(level + 3)
        _FQApp.instance().setStyleSheet(
            f'QScrollBar:vertical{{background:transparent;border:none;'
            f'width:{FLAT_SCROLL_W}px;margin:0;'
            f'padding:0 {FLAT_SCROLL_INSET}px;}}'
            f'QScrollBar:horizontal{{background:transparent;border:none;'
            f'height:{FLAT_SCROLL_W}px;margin:0;'
            f'padding:{FLAT_SCROLL_INSET}px 0;}}'
            f'QScrollBar:vertical:hover,QScrollBar:horizontal:hover{{'
            f'padding:0;}}'
            f'QScrollBar::handle{{background:{line};border:none;'
            f'border-radius:{flat_pill(FLAT_SCROLL_REST)}px;}}'
            f'QScrollBar::handle:vertical{{min-height:24px;}}'
            f'QScrollBar::handle:horizontal{{min-width:24px;}}'
            f'QScrollBar::handle:hover,QScrollBar::handle:pressed{{'
            f'background:{lift};}}'
            f'QScrollBar::add-line,QScrollBar::sub-line{{width:0;height:0;'
            f'border:none;background:transparent;}}'
            f'QScrollBar::add-page,QScrollBar::sub-page{{background:transparent;}}'
            f'QAbstractScrollArea::corner{{background:transparent;border:none;}}'
            + extra)
        return None                         # the sheet is the application's

    flat_restyle(w, sheet)
    return w


# --------------------------------------------------------------- dock chrome
# Jan, 18 December 2026, on WEBcreator: *"The boxes don't have small icons to
# float them, resize them, swap tabs, etc."* (JAN-752). He reported it on one
# app; it was true of all five that have docks.
#
# The cause was not an omission. Every one of those apps calls
# `setTitleBarWidget(QWidget())` on its panels on purpose -- the comments say
# so: "no float diamond or close button -- those let panels accidentally pop
# into a floating window", and, for the tabified groups, "the tab above it
# already names the panel, so the in-panel title is redundant" and the strip
# "wasted height the thumbnail list can use". Both arguments were about Qt's
# *native* title bar, which is a full text row with Fusion's own buttons on it.
#
# **The measurement that settles what this cost.** An empty `QWidget()` title
# bar is not a thin title bar, it is `0px` tall -- so there was nothing to grab
# either. Driven through QtTest on a bare QMainWindow, pressing the title area
# and dragging 260px moves a dock with a populated bar out to a floating window
# and does *nothing at all* to a dock with the empty one. PAGEdesigner and
# WEBcreator were carrying `Closable|Movable|Floatable` on all fourteen panels
# the whole time; the features were there and the chrome that reaches them was
# not. So "swap tabs, float, resize" was unreachable by any route except the tab
# bar, and a panel that is not in a tab group had no route at all.
#
# So this is the thin strip the two arguments above were asking for: the buttons
# and no text row. Height comes from the buttons, the title is *painted* rather
# than put in a QLabel (a label's sizeHint is a floor under the whole dock, and
# PAGEdesigner/WEBcreator spend real effort getting their docks down to 150px),
# and it is only drawn when the dock is NOT in a tab group -- when it is, the tab
# immediately above already says the name, which was the original complaint.

#: One title-bar button, square, in px. Matched to the 18px studio tab icons the
#: suite already draws rather than to Fusion's title buttons, which are the
#: chrome this look replaced.
FLAT_DOCK_BTN = 18

#: The dock separator and the splitter handle, in px. Qt's own is 4 and the
#: style's grab zone is narrower still, which is the "resize them" half of Jan's
#: sentence. MOVIEeditor had already answered this for its own splitter with 7px
#: and a hover tone, before this card existed; that is the figure, and this is
#: that fix made general.
FLAT_DOCK_GRIP = 7

#: Which tone rung the grip is. 2 reads as a grip BETWEEN panels -- one step
#: clear of the list inside them. MOVIEeditor's preview/timeline groove wants
#: the desk rung instead (-1), because there it is a gap in the window and not
#: a divider between two surfaces; it passes `rung` to say so rather than
#: keeping the hand-written copy of this that it had before.
FLAT_DOCK_GRIP_RUNG = 2


def _flat_dock_icon(kind, px=FLAT_DOCK_BTN, colour=None):
    """One title-bar glyph, drawn rather than typed.

    Procedural for the same reason `_studio_tab_icon` and `_dock_glyph_pixmap`
    already are in this suite: these land in an 18px box, and a character like
    U+29C9 is at the mercy of whichever fallback font the session resolves it
    to -- the apps' one existing typed glyph, the pin on the View toolbars, is
    an emoji codepoint and lands differently on every machine. Drawn, these are
    the same shape everywhere, and they take the text colour out of the live
    palette, so they follow the scheme like the rest of the kit.
    """
    pal = _FQApp.palette()
    fg = _FQColor(colour) if colour is not None else pal.color(_FQPalette.WindowText)
    pm = _FQPixmap(px, px)
    pm.fill(_FQt.transparent)
    p = _FQPainter(pm)
    p.setRenderHint(_FQPainter.Antialiasing)
    p.setPen(_FQPen(fg, 1.2))
    p.setBrush(_FQt.NoBrush)
    m = px * 0.26                       # the glyph sits in the middle ~half
    a, b = m, px - m
    if kind == 'close':                 # an X
        p.drawLine(a, a, b, b)
        p.drawLine(b, a, a, b)
    elif kind == 'float':               # two offset panes: it comes off the edge
        d = (b - a) * 0.3
        p.drawRect(a, a + d, b - a - d, b - a - d)
        p.drawRect(a + d, a, b - a - d, b - a - d)
    elif kind == 'dock':                # a pane pinned to one side: it goes back
        p.drawRect(a, a, b - a, b - a)
        p.fillRect(a, a, (b - a) * 0.34, b - a, fg)
    elif kind == 'tabs':                # a tab sitting over a pane: which group
        # The tab is clear of the pane rather than welded to it. Drawn joined --
        # a filled block across the top of a rectangle -- it reads as a floppy
        # disk at 18px, which in a row of three is a save button nobody meant.
        w = b - a
        p.fillRect(a, a, w * 0.46, max(1.0, px * 0.09), fg)
        p.drawRect(a, a + px * 0.16, w, w - px * 0.16)
    p.end()
    return _FQIcon(pm)


class _FlatDockBar(_FQWidget):
    """The title strip a dock panel wears: tab-group, float and close, and the
    panel's name when there is no tab above it already saying so.

    `title` is passed in and kept here rather than read back off
    `dock.windowTitle()`, and that is not belt-and-braces. GRAPHICartist and
    PAINTcanvas use `windowTitle` as the *transport* for their adaptive tab
    labels -- `_relabel_tabbar` sets it to `''` on every panel when the tabs
    collapse to icons, because "Qt re-copies each dock's windowTitle into its
    tab on every dock layout pass". Twelve of GRAPHICartist's fifteen panels and
    ten of PAINTcanvas's twelve are sitting on an empty windowTitle in a window
    that has only just opened. A bar reading that property would be blank on
    almost every panel in two of the five apps.
    """

    def __init__(self, dock, title, win, show_title=True):
        super().__init__(dock)
        self._dock, self._title, self._win = dock, title, win
        #: Assets and Colour in PAGEdesigner/WEBcreator draw their own heading
        #: inside the panel, which is why their strip was taken away in the first
        #: place ("that strip only left 'Assets' stranded below it"). They still
        #: get the buttons; they just do not get the name twice. The title is
        #: recorded on the dock either way, so the *other* panels' tab-group
        #: menus can still offer "Tab with Assets".
        self._show_title = show_title
        row = _FQHBox(self)
        row.setContentsMargins(6, 0, 1, 0)
        row.setSpacing(0)
        row.addStretch(1)
        self._tabs = self._button('tabs', 'Move this panel to another tab group')
        self._tabs.setPopupMode(_FQToolButton.InstantPopup)
        self._menu = _FQMenu(self._tabs)
        self._menu.aboutToShow.connect(self._fill_menu)
        self._tabs.setMenu(self._menu)
        self._float = self._button('float', '')
        self._float.clicked.connect(
            lambda: dock.setFloating(not dock.isFloating()))
        self._shut = self._button('close', 'Close this panel')
        self._shut.clicked.connect(dock.close)
        for b in (self._tabs, self._float, self._shut):
            row.addWidget(b)
        # A dock is told it has been re-tabbed, re-docked or raised by these
        # three between them; there is no tabify signal, and the title has to
        # appear the moment the panel stops having a tab over it.
        dock.topLevelChanged.connect(self._sync)
        dock.dockLocationChanged.connect(self._sync)
        dock.visibilityChanged.connect(self._sync)
        self._sync()

    def _button(self, kind, tip):
        b = _FQToolButton(self)
        b.setAutoRaise(True)
        b.setFocusPolicy(_FQt.NoFocus)
        b.setIconSize(_FQSize(FLAT_DOCK_BTN, FLAT_DOCK_BTN))
        b.setFixedSize(FLAT_DOCK_BTN + 4, FLAT_DOCK_BTN + 2)
        b.setIcon(_flat_dock_icon(kind))
        b._flat_kind = kind
        if tip:
            b.setToolTip(tip)
        return b

    def _sync(self, *_):
        """Follow the dock: the float button flips, and the painted title is for
        a panel with no tab above it."""
        floating = self._dock.isFloating()
        self._float._flat_kind = 'dock' if floating else 'float'
        self._float.setIcon(_flat_dock_icon(self._float._flat_kind))
        self._float.setToolTip('Dock this panel back' if floating
                               else 'Float this panel off the window')
        self.update()

    def _tabbed(self):
        win = self._win
        if win is None or self._dock.isFloating():
            return False
        try:
            return bool(win.tabifiedDockWidgets(self._dock))
        except (AttributeError, RuntimeError):
            return False

    def _groups(self):
        """The window's tab groups, as [(label, [docks])], this panel's own left
        out. A group is labelled by the first panel in it that has a name, which
        is the one `flat_dock_titlebar` was given -- see the class docstring for
        why `windowTitle` is not it."""
        win, me = self._win, self._dock
        if win is None:
            return []
        out, seen = [], set()
        for d in win.findChildren(_FQDock):
            if d in seen or d.isFloating() or not d.isVisible():
                continue
            try:
                group = [d] + list(win.tabifiedDockWidgets(d))
            except (AttributeError, RuntimeError):
                continue
            seen.update(group)
            if me in group:
                continue
            names = [n for n in (x.property('flatDockTitle') for x in group) if n]
            if names:
                out.append((names[0], group))
        return out

    def _fill_menu(self):
        """Rebuilt on every open: the arrangement it offers is the one the user
        is looking at, not the one the window started with."""
        menu, me = self._menu, self._dock
        menu.clear()
        for label, group in self._groups():
            act = menu.addAction(f'Tab with {label}')
            act.triggered.connect(
                lambda _=False, lead=group[0]: self._join(lead))
        areas = (('Move to the left side', _FQt.LeftDockWidgetArea),
                 ('Move to the right side', _FQt.RightDockWidgetArea),
                 ('Move to the top', _FQt.TopDockWidgetArea),
                 ('Move to the bottom', _FQt.BottomDockWidgetArea))
        allowed = [(t, a) for t, a in areas if me.allowedAreas() & a]
        if allowed and not menu.isEmpty():
            menu.addSeparator()
        here = self._win.dockWidgetArea(me) if self._win is not None else None
        for text, area in allowed:
            act = menu.addAction(text)
            # Already there and on its own is the one case the entry does
            # nothing; out of a tab group it is still a move.
            act.setEnabled(area != here or self._tabbed() or me.isFloating())
            act.triggered.connect(lambda _=False, ar=area: self._move(ar))

    def _join(self, lead):
        self._dock.setFloating(False)
        self._win.tabifyDockWidget(lead, self._dock)
        self._dock.raise_()
        self._dock.show()

    def _move(self, area):
        self._dock.setFloating(False)
        self._win.addDockWidget(area, self._dock)
        self._dock.show()

    def paintEvent(self, e):
        """The panel's name, painted and elided, left of the buttons.

        Painted rather than a QLabel because a label's sizeHint becomes a floor
        under the dock's width, and these apps narrow their docks to 150px on
        purpose (`resizeDocks`, and `widget.setMinimumWidth(min(..., 150))` in
        PAGEdesigner's and WEBcreator's `dock()`). A long panel name must cost
        the dock nothing, so it elides instead.
        """
        if self._tabbed() or not self._show_title:
            return
        p = _FQPainter(self)
        p.setPen(self.palette().color(_FQPalette.WindowText))
        left = self.contentsMargins().left()
        right = min((b.x() for b in (self._tabs, self._float, self._shut)),
                    default=self.width())
        box = self.rect().adjusted(left, 0, right - self.width() - 4, 0)
        if box.width() > 8:
            fm = p.fontMetrics()
            p.drawText(box, _FQt.AlignVCenter | _FQt.AlignLeft,
                       fm.elidedText(self._title, _FQt.ElideRight, box.width()))
        p.end()

    def sizeHint(self):
        return _FQSize(0, FLAT_DOCK_BTN + 2)


def flat_is_dark():
    """True when the live scheme is dark: its text is lighter than its window."""
    pal = _FQApp.palette()
    return (flat_lstar(pal.color(_FQPalette.WindowText))
            > flat_lstar(pal.color(_FQPalette.Window)))


def flat_dock_body_tone(level=1):
    """The tone inside a Studio panel, as a QColor: the bottom row's on a dark scheme.

    Jan, 24 December 2026, on JAN-1012: *"the inner panels on the right tab are
    too black... lighten them... possibly to the same colour as the bottom row
    of the app... and the same on the left tab."* On his scheme the panels were
    the window, `#0d0d0d`, against a `#262626` hint line, so on a dark scheme a
    panel wears `flat_bar_tone()` -- the rung and not the byte, so it is the
    bottom row on any scheme. On a light one nothing moves: the panel stays on
    rung `level - 1`, the window, where it has always been.
    """
    if flat_is_dark():
        return _FQColor(flat_bar_tone())
    return _FQColor(flat_tone(level - 1))


def flat_dock_titlebar(dock, title, win=None, level=1, show_title=True):
    """Give `dock` the suite's title strip, and the features it needs to work.

    The features are set here and not left to the caller because the three
    buttons are only as true as the flags behind them: `setFloating` on a dock
    without `DockWidgetFloatable` is a no-op that looks exactly like a working
    button the user is pressing wrong, and `close()` on one without
    `DockWidgetClosable` is ignored outright -- which is what GRAPHICartist,
    PAINTcanvas and MOVIEeditor had, all three pinning their panels to
    `DockWidgetMovable` alone.

    Qt's own default already carries all three, and those `setFeatures` calls
    are gone from the call sites, so **this line changes nothing today** -- it is
    here against the next one. `setFeatures(DockWidgetMovable)` is an easy and
    reasonable-looking line to write beside a `setAllowedAreas`, it is precisely
    what these three apps wrote, and it silently kills two of the three buttons
    without touching the strip they sit on. `tools/check-dock-chrome.py --live`
    is what notices if one is written after this one.

    `title` is the panel's name -- see `_FlatDockBar` for why it is a parameter
    and not `dock.windowTitle()`. It is also recorded on the dock, so that the
    *other* panels' tab-group menus can name this one.

    `show_title=False` keeps the name off the strip for a panel that already
    draws its own heading -- see `_FlatDockBar.__init__`. The buttons are the
    point of this card and every panel gets them regardless.
    """
    dock.setProperty('flatDockTitle', title)
    dock.setFeatures(dock.features()
                     | _FQDock.DockWidgetFloatable | _FQDock.DockWidgetClosable
                     | _FQDock.DockWidgetMovable)
    bar = _FlatDockBar(dock, title, win if win is not None else dock.parent(),
                       show_title)
    name = _flat_id(bar, 'flatdockbar')

    def sheet(b):
        # The strip is the panel's own tone, so it reads as the top of the panel
        # rather than as a bar sitting on it; the buttons only appear under the
        # pointer, which is how this look does hover everywhere else.
        body = flat_dock_body_tone(level)
        fill, hover, pressed = body.name(), flat_step(body, 2).name(), flat_step(body, 3).name()
        if flat_glass(b, 'clear'):          # the strip is the top of the panel's card
            fill, hover, pressed = ('transparent', flat_glass(b, 'tab'),
                                    flat_glass(b, 'tab-selected'))
        return (f'#{name}{{background:{fill};border:none;}}'
                f'#{name} QToolButton{{background:transparent;border:none;'
                f'border-radius:{FLAT_R_CARD}px;}}'
                f'#{name} QToolButton:hover{{background:{hover};}}'
                f'#{name} QToolButton:pressed{{background:{pressed};}}'
                f'#{name} QToolButton::menu-indicator{{image:none;width:0;}}')

    flat_restyle(bar, sheet, anchor=dock)
    dock_name = _flat_id(dock, 'flatdock')

    def dock_sheet(d):
        # The panel's interior -- see `flat_dock_body_tone`. The dock paints the
        # tone itself, so a panel body that paints nothing shows it rather than
        # the main window behind; and a scroll area's contents are told
        # `transparent`, because `QScrollArea.setWidget` switches
        # `autoFillBackground` on and that fill is the raw window colour, under
        # every other rule (JAN-1012). A sheet with a background is what makes Qt
        # turn that fill off again.
        #
        # The same sheet on a light scheme, carrying the window's own tone, and
        # never an empty one: clearing a dock's sheet mid-switch re-polishes its
        # whole subtree, and the next application sheet `flat_scroll` set took
        # the process down (segfault on the first dark -> light switch, measured
        # on all four Studio apps; see `flat_restyle` for the same trap).
        card = flat_glass(d, 'panel')
        if card:                            # a glass panel is a card on the sheet
            return (f'QDockWidget#{dock_name}{{background:{card};'
                    f'border:1px solid {flat_glass(d, "panel-rim")};'
                    f'border-radius:{FLAT_GLASS_CARD_R}px;}}'
                    f'QDockWidget#{dock_name} QScrollArea,'
                    f'QDockWidget#{dock_name} QScrollArea > QWidget > QWidget'
                    f'{{background:transparent;}}')
        return (f'QDockWidget#{dock_name}{{background:{flat_dock_body_tone(level).name()};}}'
                f'QDockWidget#{dock_name} QScrollArea,'
                f'QDockWidget#{dock_name} QScrollArea > QWidget > QWidget'
                f'{{background:transparent;}}')

    dock.setAttribute(_FQt.WA_StyledBackground, True)
    flat_restyle(dock, dock_sheet)
    # The glyphs are painted in the text colour, so they are stale the moment the
    # scheme moves. flat_restyle only rebuilds the sheet, hence this.
    base = bar._flat_restyle

    def restyle():
        base()
        for b in (bar._tabs, bar._float, bar._shut):
            b.setIcon(_flat_dock_icon(b._flat_kind))

    bar._flat_restyle = restyle
    dock.setTitleBarWidget(bar)
    return dock


def flat_dock_panel_menu(win, menu, docks=None):
    """Fill `menu` with a show/hide entry for every panel in `win`.

    The other half of a close button, and not an optional one: a panel you can
    shut from its own title bar and cannot get back is a worse bug than the
    missing button was. GRAPHICartist, PAINTcanvas and MOVIEeditor had no
    per-panel View entry at all -- twenty-seven panels between them with no way
    back. PAGEdesigner and WEBcreator did have one, hand-written and complete
    (PAGEdesigner's in two halves, nine in `build_studio` and the five x9 tabs
    appended by `build_x9_studio` once they exist). Generating it off the live
    window replaces those two lists with one mechanism and means a panel added
    later is on the menu the day it is added rather than the day someone
    remembers.

    **"Added later" has to mean later in the *run*, not only later in the
    source, and the first version of this only managed the second.** It scanned
    the window once, at the call site, so a panel built after the menu was never
    on it. Measured on PAINTcanvas four days after this shipped: `Main.__init__`
    runs `build_studio()` (which builds this menu) and *then*
    `build_organiser()`, so JAN-849's Organize and Metadata panels -- real
    docks, with the strip and its close button -- had no way back at all.
    `check-dock-chrome.py --live` reported `paint: closable with no way back:
    ['Metadata', 'Organize']` on `main`. So the scan is redone on every
    `aboutToShow` and new panels are appended then; an app may build a dock
    whenever it likes and the only ordering rule left is that the menu exists.

    `toggleViewAction` is Qt's own and stays checked/unchecked in step with the
    dock, including when the dock is closed from the strip above.

    **The labels are re-applied every time the menu opens, and that is not
    belt-and-braces either.** Qt re-copies the dock's `windowTitle` into that
    action whenever the title changes, so a one-shot `setText` is undone by
    GRAPHICartist's and PAINTcanvas's `_relabel_tabbar`, which blanks
    `windowTitle` on a 0ms timer to drive the collapsed tab icons -- measured:
    `setText('Layers')` then `setWindowTitle('')` leaves the action reading `''`.
    Thirteen of GRAPHICartist's fifteen entries and eleven of PAINTcanvas's
    twelve came out blank before this hung the relabel off `aboutToShow`.

    `docks` defaults to every panel the window owns, in the order Qt hands them
    back, which is the order they were built in -- and, being re-read, every
    panel it comes to own. Pass `docks` explicitly for a fixed subset; that list
    is then the whole menu and is not rescanned.
    """
    live = docks is None

    def refill():
        found = win.findChildren(_FQDock) if live else docks
        on_menu = menu.actions()
        for d in found:
            act = d.toggleViewAction()
            if act not in on_menu:
                menu.addAction(act)
            # Re-applied, not set once: see above on `_relabel_tabbar`.
            act.setText(str(d.property('flatDockTitle') or d.windowTitle()
                            or d.objectName()))

    menu.aboutToShow.connect(refill)
    refill()
    return menu


def flat_dock_separators(win, rung=FLAT_DOCK_GRIP_RUNG, extra=''):
    """Make the dock resize edges visible and grabbable.

    Jan asked for "a visible grip on the splitter, not a 2-pixel hot zone". The
    grip is a tone band, not dots: a stylesheet can only take an image from a
    file or a resource, so dots would mean shipping an asset per scheme, and
    tone is in any case how this look separates every other surface (spec 2.1,
    "told apart by tone alone"). `FLAT_DOCK_GRIP` px of it, one rung off the
    panels it divides, and it takes the highlight under the pointer so the edge
    answers before you press.

    **This sets a stylesheet on the QMainWindow, which PAGEdesigner's and
    WEBcreator's `style_separators()` says must never happen** -- "a QMainWindow
    stylesheet (even just for ::separator or QTabBar::tab) can collapse/hide
    tabbed dock panels ... that is what made the Site file-list panel
    disappear". That warning is why this is one narrow rule and nothing else,
    and it was re-measured on PAGEdesigner before being written: with this sheet
    on, all 14 docks are still visible, the tabbed group still has its 12 tabs,
    and every dock is the same size to the pixel. `tools/check-dock-chrome.py
    --live` is that measurement, kept.
    """
    def sheet(w):
        grip = flat_glass(w, 'clear') or flat_tone(rung)
        return (f'QMainWindow::separator{{background:{grip};'
                f'border:none;width:{FLAT_DOCK_GRIP}px;'
                f'height:{FLAT_DOCK_GRIP}px;}}'
                f'QMainWindow::separator:hover{{background:palette(highlight);}}'
                + extra)

    flat_restyle(win, sheet)
    return win


def flat_splitter(sp, rung=FLAT_DOCK_GRIP_RUNG, extra=''):
    """The same grip on a QSplitter inside a panel.

    MOVIEeditor's timeline splitter already did exactly this by hand, at the
    same 7px with a highlight hover, which is where `FLAT_DOCK_GRIP` comes from;
    the others were on Qt's default and were the hot zone Jan could not find.
    That app now calls this with its own `rung` instead of carrying the copy.
    """
    sp.setHandleWidth(FLAT_DOCK_GRIP)
    name = _flat_id(sp, 'flatsplit')

    def sheet(s):
        grip = flat_glass(s, 'clear') or flat_tone(rung)
        return (f'#{name}::handle{{background:{grip};border:none;}}'
                f'#{name}::handle:hover{{background:palette(highlight);}}' + extra)

    flat_restyle(sp, sheet)
    return sp
'''


# =============================================================================
# The glass kit (JAN-1138). PAGEdesigner's glass, for the four apps that wear it.
# A second block rather than more of KIT, because three of the seven apps --
# the launcher, PAGEcreator and DRAWmaster -- have no glass: they carry only
# KIT, whose `flat_glass` is then a function that always answers None. Change
# it here and run --write; it is stamped straight after the flat kit.
#
# Nothing in it differs between the Linux and the Windows build except the two
# functions between its "only part that differs" markers, which talk to DWM.
# =============================================================================
GLASS_APPS = ["digitalartist", "movie", "paint", "webcreator"]

GLASS_BEGIN = "# --- glass kit -- generated by tools/check-flat.py --write ---------------------"
GLASS_END = "# --- end glass kit -------------------------------------------------------------"

#: spec/glass-tokens.json, the table PAGEdesigner and GRAPHICartist carry too.
GLASS_TABLE = ROOT / "spec" / "glass-tokens.json"

GLASS = r'''# Glass (JAN-1138): PAGEdesigner's glass (JAN-1123 to JAN-1136) in the four apps
# that tint themselves from the wallpaper. Jan chose the look by eye on
# PAGEdesigner (JAN-1134): strong glass, no grain. Route A (JAN-1124): the main
# window is see-through and the *desktop* frosts what is behind it. The app never
# paints frost of its own, so a see-through window is only readable while the
# desktop is frosting it, and the app asks rather than assumes. Anything other
# than a clear "frosted" is solid: not Hyprland or Windows, no answer, an answer
# that does not parse. The failure direction is always today's look.
#
# Off by default. The setting is one file for the suite, one entry per app
# (GLASS_SETTINGS); JUSTA_GLASS=1 or 0 forces it for one launch.
#
# What stays solid: the document (the app's own `glass_solid` surfaces), dialogs,
# floating panels, and every picture the app takes of itself. The chrome
# surfaces themselves go glass through the flat kit's `flat_glass`.
#
# From the first frame (JAN-1157, PAGEdesigner's JAN-1152): the desktop can only
# say it frosts a window once the window is on the screen, so each answer is
# kept in the settings file and the next start wears it from before the window's
# widgets are built. The desktop is still asked every time; an answer that
# differs wins, and is kept in its turn. So `glass_install` is the first thing
# each main window's constructor does.
#
# Pop-ups (menus, right-click menus, combo lists, tooltips) are made see-through
# before their windows exist, and wear glass only when the desktop frosts pop-ups
# too -- Hyprland's `decoration:blur:popups`, one switch for every app. Otherwise
# they keep the solid look. On Windows they stay solid.
import json as _GJson, os as _GOs, socket as _GSocket, sys as _GSys
import threading as _GThread, time as _GTime
from PySide6.QtCore import (QEvent as _GEvent, QFileSystemWatcher as _GWatcher,
                            QObject as _GObject, QRectF as _GRectF, QSize as _GSize,
                            QTimer as _GTimer, Qt as _GQt, Signal as _GSignal)
from PySide6.QtGui import (QBrush as _GBrush, QColor as _GColor,
                           QGuiApplication as _GGuiApp, QImage as _GImage,
                           QLinearGradient as _GGradient, QPainter as _GPainter,
                           QPalette as _GPalette, QPen as _GPen)
from PySide6.QtWidgets import (QApplication as _GApp, QComboBox as _GCombo,
                               QMenu as _GMenu)

#: The glass table, spec/glass-tokens.json: PAGEdesigner's §3.11 value for value,
#: (tint, solidity) per layer and theme. `tools/check-flat.py` fails if the two
#: disagree. None is "the live scheme's": see `glass_tints`.
GLASS_TOKENS = {
    'light': {
        'sheet': ('#f6f0fa', 0.45), 'desk': ('#9690a0', 0.72),
        'panel': ('#ffffff', 0.28), 'panel-rim': ('#ffffff', 0.71),
        'tab': ('#ffffff', 0.16), 'tab-selected': ('#ffffff', 0.43),
        'tab-border': ('#000000', 0.16), 'field': ('#ffffff', 0.35),
        'edge': ('#ffffff', 0.71), 'text': ('#000000', 1),
        'text-muted': ('#000000', 1), 'text-faint': ('#565656', 1),
    },
    'dark': {
        'sheet': ('#181320', 0.25), 'desk': ('#0f0c14', 0.56),
        'panel': ('#ffffff', 0.06), 'panel-rim': ('#ffffff', 0.24),
        'tab': ('#ffffff', 0.05), 'tab-selected': ('#ffffff', 0.13),
        'tab-border': ('#ffffff', 0.11), 'field': ('#000000', 0.20),
        'edge': ('#ffffff', 0.35), 'text': (None, 1),
        'text-muted': (None, 1), 'text-faint': ('#6e6e6e', 1),
    },
}

#: The window's rim (PAGEdesigner's `App::Glass`): 1.5px, corner 18, full
#: strength at the top, 55% of it a quarter of the way down, 35% at the bottom.
GLASS_RIM_W = 1.5
GLASS_RIM_R = 18
GLASS_RIM_FADE = (0.55, 0.35)

#: §8's 4.5 to 1 for text, aimed at 4.6 so the desktop's rounding cannot take it
#: under; and the wallpaper averaged in 32px cells, finer than the frost.
GLASS_TEXT_TARGET = 4.6
GLASS_CELL_PX = 32
GLASS_MICA_BUILD = 22621

GLASS_SETTINGS = _GOs.path.expanduser('~/.local/share/justapps/glass.json')

_GLASS = {
    'app': '', 'photographing': False, 'assume_desktop': False,
    'window': None, 'see_through': False, 'frosted': False,
    'why': 'not asked yet', 'watch': None, 'backdrop_watch': None,
    'backdrop': [(255, 255, 255), (0, 0, 0)], 'backdrop_from': 'the worst case',
    'gen': 0, 'cache': None,
    'popups': False, 'popup_floor': 1.0, 'popup_watch': None,
}


def _glass_log(text):
    if _GOs.environ.get('JUSTA_GLASS') is not None:
        print(f'glass: {text}', file=_GSys.stderr)


# ------------------------------------------------------------------ the switch

def glass_saved(app=None):
    """What the settings file says for `app`; False when it says nothing."""
    try:
        with open(GLASS_SETTINGS, encoding='utf-8') as fh:
            return bool(_GJson.load(fh).get('apps', {}).get(app or _GLASS['app'], False))
    except (OSError, ValueError, AttributeError):
        return False


def glass_wanted(app=None):
    """Glass asked for: JUSTA_GLASS for one launch, else the settings file. Off by default."""
    forced = (_GOs.environ.get('JUSTA_GLASS') or '').strip().lower()
    if forced in ('1', 'on', 'true'):
        return True
    if forced in ('0', 'off', 'false'):
        return False
    return glass_saved(app)


def _glass_read():
    try:
        with open(GLASS_SETTINGS, encoding='utf-8') as fh:
            data = _GJson.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _glass_write(data):
    try:
        _GOs.makedirs(_GOs.path.dirname(GLASS_SETTINGS), exist_ok=True)
        tmp = GLASS_SETTINGS + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            _GJson.dump(data, fh, indent=1, sort_keys=True)
        _GOs.replace(tmp, GLASS_SETTINGS)
    except OSError:
        pass


def glass_save(on, app=None):
    """Remember the switch for `app`, leaving the other apps' entries alone."""
    data = _glass_read()
    data.setdefault('apps', {})[app or _GLASS['app']] = bool(on)
    _glass_write(data)


def glass_desktop_said(app=None):
    """What the desktop last said about `app`'s window (JAN-1157), for the next
    start to wear from its first frame: {'frosted', 'popups', 'floor', 'finish',
    'backdrop'}, or {} when it has never been asked or the entry does not parse."""
    said = _glass_read().get('desktop', {})
    said = said.get(app or _GLASS['app']) if isinstance(said, dict) else None
    if not isinstance(said, dict):
        return {}
    try:
        out = {'frosted': said.get('frosted') is True, 'popups': said.get('popups') is True,
               'floor': min(1.0, max(0.0, float(said.get('floor', 1.0))))}
        finish = said.get('finish')
        out['finish'] = tuple(float(v) for v in finish) if finish else None
        if out['finish'] is not None and len(out['finish']) != 3:
            out['finish'] = None
        backdrop = said.get('backdrop')
        out['backdrop'] = ([tuple(float(v) for v in c[:3]) for c in backdrop]
                           if backdrop else None)
    except (TypeError, ValueError, IndexError):
        return {}
    return out


def glass_remember(app=None, **said):
    """Keep what the desktop said (the keys of `glass_desktop_said`), merged into
    `app`'s entry, for the next start. Written only when something moved."""
    data = _glass_read()
    desk = data.get('desktop')
    if not isinstance(desk, dict):
        desk = data['desktop'] = {}
    entry = desk.get(app or _GLASS['app'])
    entry = dict(entry) if isinstance(entry, dict) else {}
    new = dict(entry, **{k: (list(v) if isinstance(v, tuple) else v) for k, v in said.items()})
    if 'backdrop' in said and said['backdrop'] is not None:
        new['backdrop'] = [list(c) for c in said['backdrop']]
    if new != entry:
        desk[app or _GLASS['app']] = new
        _glass_write(data)


def glass_why_unavailable():
    """Why this run could not have glass even switched on; '' when it could."""
    if _GLASS['photographing']:
        return 'the window is being photographed'
    platform = _GGuiApp.platformName()
    if platform not in ('wayland', 'windows') and not _GLASS['assume_desktop']:
        return f'the {platform} platform has no desktop to frost the window'
    return ''


def glass_painting():
    """Whether the main window is wearing glass right now."""
    return _FLAT_GLASS['window'] is not None


def glass_switch_state():
    """(enabled, ticked, note) for the Glass switch in every Appearance menu."""
    why = glass_why_unavailable()
    if why:
        return False, False, f'Glass is not available: {why}'
    on = glass_wanted()
    if not on:
        return True, False, ''
    if not _GLASS['see_through']:
        return True, True, 'Glass starts the next time the app is opened'
    if not _GLASS['frosted']:
        return True, True, f'Solid for now: {_GLASS["why"]}'
    return True, True, ''


def glass_set(on):
    """The Glass switch: remember it, and wear it or drop it now where that can be done."""
    glass_save(on)
    _glass_update()


def _glass_menu(menu):
    menu.addSeparator()
    act = menu.addAction('Glass')
    act.setCheckable(True)
    act.setToolTip('See-through bars and panels, frosted by the desktop; '
                   'the document stays solid')
    note = menu.addAction('')
    note.setEnabled(False)

    def refresh():
        enabled, ticked, text = glass_switch_state()
        act.blockSignals(True)
        act.setEnabled(enabled)
        act.setChecked(ticked)
        act.blockSignals(False)
        note.setText(text)
        note.setVisible(bool(text))

    act.toggled.connect(glass_set)
    menu.aboutToShow.connect(refresh)
    refresh()


# ------------------------------------------------------------- readability

def _glass_linear(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def glass_luminance(rgb):
    r, g, b = rgb[:3]
    return 0.2126 * _glass_linear(r) + 0.7152 * _glass_linear(g) + 0.0722 * _glass_linear(b)


def glass_contrast(a, b):
    la, lb = glass_luminance(a), glass_luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def glass_over(top, alpha, under):
    """`top` at `alpha` painted over the opaque `under`, on the 0-255 values."""
    return tuple(alpha * t + (1 - alpha) * u for t, u in zip(top[:3], under[:3]))


def _glass_gain(x, k):
    """Hyprland's blurprepare contrast, on one 0-1 channel."""
    x = min(1.0, max(0.0, x))
    upper = x >= 0.5
    y = 1.0 - x if upper else x
    a = 0.5 * (2.0 * y) ** k
    return 1.0 - a if upper else a


def glass_backdrop(cells, finish):
    """Every colour the frost can put behind the window, from the wallpaper's cells.

    PAGEdesigner's `backdrop()`: the lightest, darkest and most colourful cells,
    each run through Hyprland's finish (`contrast`, `brightness`, `vibrancy`, in
    the order its shaders apply them) with the saturation boost at none, half and
    all of it. No cells or no finish: the worst there is, white and black.
    """
    if not cells or not finish:
        return [(255, 255, 255), (0, 0, 0)]
    contrast, brightness, vibrancy = finish
    each = 12
    by_lum = sorted(cells, key=glass_luminance)
    picked = by_lum[:each] + by_lum[-each:]
    picked += sorted(cells, key=lambda c: -_GColor(*c).hslSaturationF())[:each]
    out = []
    for cell in picked:
        r, g, b = (_glass_gain(v / 255.0, contrast) * max(1.0, brightness) for v in cell)
        prepared = _GColor.fromRgbF(min(1.0, r), min(1.0, g), min(1.0, b))
        h, s, l, _a = prepared.getHslF()
        k = min(1.0, brightness)
        for boost in (0.0, 0.5, 1.0):
            vivid = _GColor.fromHslF(max(0.0, h), min(1.0, s + boost * max(0.0, vibrancy)), l)
            out.append((vivid.redF() * 255 * k, vivid.greenF() * 255 * k,
                        vivid.blueF() * 255 * k))
    return out


def glass_sheet_floor(tint, chosen, layers, texts, behind):
    """The least solidity, from `chosen` up in hundredths, at which every text
    colour reads at GLASS_TEXT_TARGET on every layer stack, over every backdrop
    colour. 1.0 if nothing short of solid does (PAGEdesigner's `sheetFloor`)."""
    def passes(a):
        for b in behind:
            base = glass_over(tint, a, b)
            for stack in layers:
                under = base
                for col, alpha in stack:
                    under = glass_over(col, alpha, under)
                if any(glass_contrast(t, under) < GLASS_TEXT_TARGET for t in texts):
                    return False
        return True
    step = int(-(-(min(1.0, max(0.0, chosen)) * 100 - 1e-3) // 1))
    for n in range(step, 100):
        if passes(n / 100.0):
            return n / 100.0
    return 1.0


def _glass_rgb(name):
    c = _GColor(name)
    return (c.red(), c.green(), c.blue())


def glass_theme():
    return 'dark' if flat_is_dark() else 'light'


def glass_tints(pal=None):
    """The sheet's and the desk's tints: the live scheme's window and desk tones.

    The one place this differs from PAGEdesigner, decided on WEBcreator
    (JAN-1138). PAGEdesigner's two tints are literals taken from Jan's
    wallpaper; these apps already tint every surface from the desktop's scheme,
    which is itself made from the wallpaper. So glass keeps that: the sheet is
    the window's own tone and the desk the desk's, at the table's solidities. The
    bars, panels and desk then follow a wallpaper change in glass exactly as they
    do in solid mode.
    """
    return flat_ladder_base(), flat_desk_colour()


def glass_text(theme=None):
    """(text, faint) as '#rrggbb' for the glass window in `theme`."""
    theme = theme or glass_theme()
    t = GLASS_TOKENS[theme]
    text = t['text'][0] or _FQApp.palette().color(_GPalette.WindowText).name()
    return text, t['text-faint'][0]


def glass_layers():
    """{layer: 'rgba(...)'} in the current theme, for `flat_glass`; cached.

    The sheet is the table's solidity or the readability floor for the
    wallpaper behind the window, whichever is more solid; the desk is never
    less solid than the sheet. The desk is painted *over* the sheet here (it
    is a scroll area's viewport) but must look as if it replaced it, so its
    colour is the one that, over the sheet, gives the desk.
    """
    theme = glass_theme()
    sheet_tint, desk_tint = glass_tints()
    text, _faint = glass_text(theme)
    key = (theme, sheet_tint.rgb(), desk_tint.rgb(), text, _GLASS['gen'],
           _GLASS['popup_floor'])
    cache = _GLASS['cache']
    if cache is not None and cache[0] == key:
        return cache[1]
    t = GLASS_TOKENS[theme]
    lay = {k: (_glass_rgb(v[0]), v[1]) for k, v in t.items() if v[0]}
    stacks = [[], [lay['panel']], [lay['panel'], lay['tab']],
              [lay['panel'], lay['tab-selected']], [lay['panel'], lay['field']]]
    s_rgb = (sheet_tint.red(), sheet_tint.green(), sheet_tint.blue())
    s_a = glass_sheet_floor(s_rgb, t['sheet'][1], stacks, [_glass_rgb(text)],
                            _GLASS['backdrop'])
    d_a = max(t['desk'][1], s_a)
    d_rgb = (desk_tint.red(), desk_tint.green(), desk_tint.blue())
    # Over the sheet, a colour c at alpha o gives alpha 1-(1-o)(1-s); solve for
    # the desk's alpha d and its colour (premultiplied), then clamp.
    o = 1.0 if s_a >= 1 else 1 - (1 - d_a) / (1 - s_a)
    if o <= 0:
        over_desk = (d_rgb, 0.0)
    else:
        under = (1 - o) * s_a
        over_desk = (tuple(min(255.0, max(0.0, (d_a * d - under * s) / o))
                           for d, s in zip(d_rgb, s_rgb)), o)

    def rgba(rgb, a):
        return 'rgba(%d,%d,%d,%d)' % (round(rgb[0]), round(rgb[1]), round(rgb[2]),
                                      round(a * 255))
    out = {name: rgba(*v) for name, v in lay.items()
           if name not in ('text', 'text-muted', 'text-faint')}
    out['clear'] = 'transparent'
    out['desk'] = rgba(*over_desk)
    out['desk-own'] = rgba(d_rgb, d_a)
    out['sheet'] = rgba(s_rgb, s_a)
    out['_sheet'] = (s_rgb, s_a)
    out['_desk'] = (d_rgb, d_a)
    # A pop-up is the window's sheet on a window of its own (JAN-1157), never
    # less solid than the desktop's pop-up floor: Hyprland drops a pop-up's
    # pixels *below* `popups_ignorealpha`, so a hundredth above it.
    p_a = max(s_a, min(1.0, _GLASS['popup_floor'] + 0.01))
    out['popup'] = rgba(s_rgb, p_a)
    out['_popup'] = (s_rgb, p_a)
    out['popup-text'], out['popup-faint'] = text, _faint
    _GLASS['cache'] = (key, out)
    return out


def glass_panel(w):
    """Mark `w`, a panel that is not a QDockWidget -- DIGITALartist's floating
    pods -- as a glass card: `panel` with its rim, its contents on the card."""
    w.setProperty('glassPanel', True)
    return w


def glass_window_rules(win):
    """The glass window's own rules for what Qt's style, or an app's own sheet,
    would otherwise fill solid: the window's own background, fields, buttons,
    text panes, the plain toolbars, and the panels `glass_panel` marks.

    In the main window's stylesheet, which is where a rule can reach every one
    of them, and scoped to the window's own panels, toolbars, status bar and
    central widget: a dialog is a child of the main window too, so a bare
    `QLineEdit` rule would reach into every dialog it opens. A palette would
    not do it -- Qt's stylesheet machinery puts a styled widget's palette back
    on every polish, and the main window wears a sheet.
    """
    if flat_glass(win, 'clear') is None:
        return ''
    central = win.centralWidget()
    if central is not None and not central.property('glassChrome'):
        central.setProperty('glassChrome', True)
    scopes = ['QMainWindow > QDockWidget', 'QMainWindow > QToolBar',
              'QMainWindow > QStatusBar', '*[glassChrome="true"]',
              '*[glassPanel="true"]']

    def sel(what):
        return ','.join(f'{sc} {what}' for sc in scopes)
    # A marked panel's own id rule (DIGITALartist's `#pod`) outranks an
    # attribute alone, so each one is named by its id as well.
    panel = ','.join(['*[glassPanel="true"]'] + sorted(
        {f'#{p.objectName()}[glassPanel="true"]' for p in win.findChildren(_FQWidget)
         if p.property('glassPanel') and p.objectName()}))
    g = glass_layers()
    text, _faint = glass_text()
    # The pop-ups (JAN-1157), only while the desktop frosts them. Unscoped on
    # purpose: a menu, a combo's list and a tooltip are windows of their own
    # wherever they open, and this sheet reaches every one that opens from
    # this window or its dialogs. Later in the sheet than an app's own `QMenu`
    # or `QWidget` rule, so it wins the tie. A combo's list and a tooltip are
    # clear, over a fill `_GlassPopups` paints: the combo's container takes no
    # sheet background (it paints the style's solid menu panel), and a tooltip
    # given one paints it twice. The menu bar's pulldowns are the bar's own
    # sheet (`flat_menubar`).
    pop = ''
    if _FLAT_GLASS['popups']:
        p, pt, pf = g['popup'], g['popup-text'], g['popup-faint']
        pop = (f'QMenu{{background:{p};color:{pt};}}'
               f'QToolTip{{background:transparent;color:{pt};}}'
               f'QMenu::item:disabled{{color:{pf};}}'
               f'QComboBox QAbstractItemView,QComboBox QAbstractItemView QWidget'
               f'{{background:transparent;color:{pt};}}')
    return pop + (
        'QMainWindow{background:transparent;}'
        'QMainWindow::separator{background:transparent;}'
        'QMainWindow::separator:hover{background:palette(highlight);}'
        'QMainWindow > QToolBar{background:transparent;border:none;}'
        'QMainWindow > QStatusBar{background:transparent;border:none;}'
        f'{panel}{{background:{g["panel"]};border:1px solid {g["panel-rim"]};'
        f'border-radius:{FLAT_GLASS_CARD_R}px;}}'
        '*[glassPanel="true"] QWidget{background:transparent;}'
        f'{sel("QLineEdit")},{sel("QComboBox")}'
        f'{{background:{g["field"]};border:none;border-radius:{FLAT_R_CARD}px;'
        f'padding:2px 4px;color:{text};}}'
        # A spin box keeps its border: styling one takes Qt's arrows away.
        f'{sel("QAbstractSpinBox")}{{background:{g["field"]};color:{text};}}'
        f'{sel("QTextEdit")},{sel("QPlainTextEdit")}'
        f'{{background:{g["field"]};border:none;color:{text};}}'
        f'{sel("QPushButton")}{{background:{g["tab"]};border:1px solid {g["tab-border"]};'
        f'border-radius:{FLAT_R_CARD}px;padding:3px 10px;color:{text};}}'
        f'{sel("QPushButton:hover")},{sel("QPushButton:checked")},{sel("QPushButton:pressed")}'
        f'{{background:{g["tab-selected"]};}}'
        f'{sel("QPushButton:disabled")}{{color:{_faint};}}')


#: Where the glass rules start in the main window's sheet. Everything before it
#: belongs to whoever set the sheet (`flat_dock_separators`, in three of the four).
GLASS_MARK = '/* glass (JAN-1138) */'


def _glass_tail():
    """The glass window's rules as they go on the end of its sheet, or ''."""
    win = _GLASS['window']
    rules = glass_window_rules(win) if win is not None else ''
    return GLASS_MARK + rules if rules else ''


def _glass_own_window_sheet():
    """Put `glass_window_rules` on the end of the main window's sheet, or take
    them off, leaving the rest of the sheet exactly as its owner set it. Run
    after every repolish, because an owner that sets the sheet again outside
    `flat_restyle` does not know the rules are there; a no-op when they are."""
    win = _GLASS['window']
    if win is None:
        return
    try:
        cur = win.styleSheet()
    except RuntimeError:
        return
    new = cur.split(GLASS_MARK, 1)[0] + _glass_tail()
    if new != cur:
        win.setStyleSheet(new)


def _glass_palette_hook(pal, polarity):
    """Glass text colours, only while the window wears glass (§3.11's text rows)."""
    if not glass_painting():
        return pal
    t = GLASS_TOKENS['dark' if polarity == 'dark' else 'light']
    pal = _GPalette(pal)
    if t['text'][0]:
        ink = _GColor(t['text'][0])
        for grp in (_GPalette.Active, _GPalette.Inactive):
            for role in (_GPalette.WindowText, _GPalette.Text, _GPalette.ButtonText,
                         _GPalette.PlaceholderText):
                pal.setColor(grp, role, ink)
    faint = _GColor(t['text-faint'][0])
    for role in (_GPalette.WindowText, _GPalette.Text, _GPalette.ButtonText):
        pal.setColor(_GPalette.Disabled, role, faint)
    return pal


# ---------------------------------------------------------------- painting

class _GlassSheet(_GObject):
    """Paints the main window's own surface: the one sheet over the whole of it,
    replacing what was there, and the rim on top -- or, while the window is
    see-through but not frosted, the window's own colour, solid."""

    def eventFilter(self, obj, ev):
        if ev.type() == _GEvent.Polish and obj is _GLASS['window']:
            # The window's own glass rules, once its constructor has built what
            # they name (the central widget, the marked panels) and before any
            # of it is polished: a window wearing glass from its first frame is
            # never repolished to pick them up (JAN-1157).
            _glass_own_window_sheet()
        if ev.type() == _GEvent.Paint and obj is _GLASS['window']:
            if _GLASS['popup_watch'] is None and glass_hypr_dir():
                _GTimer.singleShot(0, _glass_watch_popups)
            p = _GPainter(obj)
            p.setCompositionMode(_GPainter.CompositionMode_Source)
            if glass_painting():
                (r, g, b), a = glass_layers()['_sheet']
                p.fillRect(obj.rect(), _GColor(int(r), int(g), int(b), round(a * 255)))
                edge = _GColor(GLASS_TOKENS[glass_theme()]['edge'][0])
                edge.setAlphaF(GLASS_TOKENS[glass_theme()]['edge'][1])
                p.setCompositionMode(_GPainter.CompositionMode_SourceOver)
                fade = _GGradient(0, 0, 0, obj.height())
                for at, k in ((0.0, 1.0), (0.25, GLASS_RIM_FADE[0]), (1.0, GLASS_RIM_FADE[1])):
                    c = _GColor(edge)
                    c.setAlphaF(edge.alphaF() * k)
                    fade.setColorAt(at, c)
                p.setRenderHint(_GPainter.Antialiasing, True)
                p.setPen(_GPen(_GBrush(fade), GLASS_RIM_W))
                p.setBrush(_GQt.NoBrush)
                p.drawRoundedRect(_GRectF(obj.rect()).adjusted(1, 1, -1, -1),
                                  GLASS_RIM_R, GLASS_RIM_R)
            else:
                p.fillRect(obj.rect(), _FQApp.palette().color(_GPalette.Window))
            p.end()
        return False


def glass_solid(w):
    """Mark `w` as part of the document: it keeps painting itself solid on glass.

    For the app's own document surfaces -- the web page, the canvas, the video
    preview, the clips -- which paint themselves and so need nothing but to keep
    `autoFillBackground` and their own paint. Recorded so the tests can find
    every one and check it is still solid on glass.
    """
    w.setProperty('glassSolid', True)
    return w


def _glass_update(force=False):
    """Wear glass or drop it, after anything it depends on has moved; `force`
    restyles even when neither moved."""
    win = _GLASS['window']
    want = (win is not None and _GLASS['see_through'] and _GLASS['frosted']
            and glass_wanted())
    popups = want and _GLASS['popups']
    if not force and want == glass_painting() and popups == _FLAT_GLASS['popups']:
        return                              # a backdrop change repaints itself
    _FLAT_GLASS['window'] = win if want else None
    _FLAT_GLASS['layers'] = glass_layers if want else {}
    _FLAT_GLASS['popups'] = popups
    _FLAT_GLASS['gen'] += 1
    _GLASS['gen'] += 1
    took = _GTime.monotonic()
    follower = theme_follow_desktop()
    if follower is not None:
        follower.reapply()                  # the text colours; repolishes as well
    theme_repolish()
    if win is not None:
        win.update()
    _glass_log(('painting glass' if want else 'solid')
               + f'; pop-ups {"glass" if popups else "solid"}'
               + f' (restyled in {(_GTime.monotonic() - took) * 1000:.0f} ms)')


# ---------------------------------------------------- asking the desktop

def glass_hypr_dir():
    """Hyprland's socket directory for this session; '' when it is not Hyprland."""
    run = _GOs.environ.get('XDG_RUNTIME_DIR', '')
    sig = _GOs.environ.get('HYPRLAND_INSTANCE_SIGNATURE', '')
    if not run or not sig or '/' in sig:
        return ''
    return _GOs.path.join(run, 'hypr', sig)


def glass_hypr_ask(request, folder=None, timeout=0.5):
    """One question on Hyprland's request socket; the answer, or None."""
    folder = folder or glass_hypr_dir()
    if not folder:
        return None
    try:
        with _GSocket.socket(_GSocket.AF_UNIX, _GSocket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(_GOs.path.join(folder, '.socket.sock'))
            s.sendall(request.encode())
            out = b''
            while True:
                part = s.recv(65536)
                if not part:
                    break
                out += part
            return out.decode('utf-8', 'replace') or None
    except (OSError, ValueError):
        return None


def _glass_json(text):
    try:
        out = _GJson.loads(text)
    except (TypeError, ValueError):
        return None
    return out


def glass_find_window(clients, pid, title):
    """This window's address in Hyprland's `j/clients`: this process and this
    title, or failing that this process's largest window. '' if none."""
    best, area = '', -1
    for c in _glass_json(clients) or []:
        if not isinstance(c, dict) or c.get('pid') != pid or not c.get('address'):
            continue
        if title and c.get('title') == title:
            return c['address']
        size = c.get('size') or [0, 0]
        if size[0] * size[1] > area:
            best, area = c['address'], size[0] * size[1]
    return best


def _glass_bool(text, key):
    o = _glass_json(text)
    if not isinstance(o, dict):
        return None
    v = o.get(key)
    if isinstance(v, bool):
        return v
    v = o.get('value', v)
    return v if isinstance(v, bool) else None


def glass_judge(blur, no_blur, opaque):
    """(frosted, why) from `getoption decoration:blur:enabled`, `getprop no_blur`
    and `getprop opaque`: frosted only when all three say so."""
    o = _glass_json(blur)
    if isinstance(o, dict) and isinstance(o.get('bool'), bool):
        on = o['bool']
    elif isinstance(o, dict) and isinstance(o.get('int'), int):
        on = o['int'] != 0
    else:
        return False, 'the desktop did not say whether frost is on'
    if not on:
        return False, 'the desktop has frost switched off'
    nb = _glass_bool(no_blur, 'no_blur')
    if nb is None:
        return False, 'the desktop did not say whether it frosts this window'
    if nb:
        return False, 'the desktop does not frost this window'
    op = _glass_bool(opaque, 'opaque')
    if op is None:
        return False, 'the desktop did not say whether this window is forced opaque'
    if op:
        return False, 'the desktop forces this window opaque'
    return True, 'the desktop frosts this window'


def glass_judge_windows(build, effects, asked=False, extend=0, backdrop=0):
    """(frosted, why) from Windows' answers, PAGEdesigner's `judgeWindows`.
    `effects` is Transparency effects: True, False or None for unknown."""
    if not build:
        return False, 'Windows did not say which version it is'
    if build < GLASS_MICA_BUILD:
        return False, (f'this Windows (build {build}) cannot frost a window; that needs '
                       f'Windows 11 22H2, build {GLASS_MICA_BUILD}, or later')
    if effects is None:
        return False, 'Windows did not say whether transparency effects are on'
    if not effects:
        return False, 'transparency effects are off in Windows Settings'
    if not asked:
        return True, 'Windows can frost this window'
    if extend != 0:
        return False, ('Windows would not take the window\'s frame over its whole area '
                       f'(0x{extend & 0xffffffff:08x})')
    if backdrop != 0:
        return False, f'Windows would not put Mica behind this window (0x{backdrop & 0xffffffff:08x})'
    return True, 'Windows frosts this window'


def glass_option_number(text):
    """A number from `j/getoption`'s answer, or None."""
    o = _glass_json(text)
    if not isinstance(o, dict):
        return None
    v = o.get('float', o.get('int'))
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return None
    return float(v)


def glass_option_bool(text):
    """A yes or no from `j/getoption`'s answer, or None."""
    o = _glass_json(text)
    if isinstance(o, dict) and isinstance(o.get('bool'), bool):
        return o['bool']
    if isinstance(o, dict) and isinstance(o.get('int'), int) and not isinstance(o['int'], bool):
        return o['int'] != 0
    return None


def glass_judge_popups(popups, ignorealpha):
    """(frosted, floor) for the pop-ups, from `getoption decoration:blur:popups`
    and `popups_ignorealpha` (JAN-1157). Anything short of a clear yes and a
    floor is solid pop-ups, with a floor of 1."""
    if glass_option_bool(popups) is not True:
        return False, 1.0
    floor = glass_option_number(ignorealpha)
    if floor is None:
        return False, 1.0
    return True, min(1.0, max(0.0, floor))


def _glass_finish(folder):
    """Hyprland's (contrast, brightness, vibrancy), or None if any is not read."""
    out = []
    for name in ('contrast', 'brightness', 'vibrancy'):
        v = glass_option_number(glass_hypr_ask(f'j/getoption decoration:blur:{name}', folder))
        if v is None:
            return None
        out.append(v)
    return tuple(out)


# --- the only part that differs between Linux and Windows ---------------------

def _glass_windows_transparency():
    """Settings > Personalisation > Colours > Transparency effects: True, False or None.

    Microsoft documents this setting only as WinRT's
    `UISettings.AdvancedEffectsEnabled`, which a PyInstaller build cannot call
    without a WinRT binding. This reads the value that setting writes,
    HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize
    \\EnableTransparency, which Microsoft does not document; anything but a clear
    1 or 0 is "not known", and not known is solid.
    """
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
            v, _t = winreg.QueryValueEx(k, 'EnableTransparency')
        return {1: True, 0: False}.get(v)
    except (ImportError, OSError):
        return None


def _glass_windows_ask(win, dark):
    """Ask DWM for Mica behind the whole window; (frosted, why). Windows only.

    `DwmExtendFrameIntoClientArea` with -1 margins lets DWM use the window's own
    alpha, and `DWMWA_SYSTEMBACKDROP_TYPE` = `DWMSBT_MAINWINDOW` puts Mica
    behind it (Windows 11 build 22621 on). Asked again on every show and every
    time it comes to the front: since Qt 6.10 Qt resets the frame margins to 0 whenever it
    re-applies the window's flags (qwindowswindow.cpp).
    """
    import ctypes
    build = getattr(_GSys.getwindowsversion(), 'build', 0)
    effects = _glass_windows_transparency()
    asked, extend, backdrop = False, 0, 0
    if win.testAttribute(_GQt.WA_TranslucentBackground) and build >= GLASS_MICA_BUILD \
            and effects:
        asked = True
        try:
            dwm = ctypes.windll.dwmapi
            hwnd = ctypes.c_void_p(int(win.winId()))
            on = ctypes.c_int(1 if dark else 0)
            dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))

            class _Margins(ctypes.Structure):
                _fields_ = [('l', ctypes.c_int), ('r', ctypes.c_int),
                            ('t', ctypes.c_int), ('b', ctypes.c_int)]
            whole = _Margins(-1, -1, -1, -1)
            extend = dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(whole))
            mica = ctypes.c_int(2)
            backdrop = (dwm.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(mica),
                                                  ctypes.sizeof(mica))
                        if extend == 0 else -1)
            if extend == 0 and backdrop != 0:   # half done is undone
                none = _Margins(0, 0, 0, 0)
                dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(none))
        except (AttributeError, OSError, ValueError) as e:
            return False, f'Windows did not take the request ({e})'
    _glass_log(f'Windows build {build}, transparency effects {effects}, asked {asked}, '
               f'extend 0x{extend & 0xffffffff:08x}, backdrop 0x{backdrop & 0xffffffff:08x}')
    return glass_judge_windows(build, effects, asked, extend, backdrop)

# --- end of the part that differs ---------------------------------------------


class _GlassFrost(_GObject):
    """Asks the desktop whether it frosts the window: on show, when it comes to the front, and
    whenever Hyprland re-reads its settings. Starts solid; turns frosted only on
    a clear answer. Hyprland's questions run off the main thread, so a desktop
    that does not answer never holds the window up."""
    answered = _GSignal(bool, str, object)
    reloaded = _GSignal()

    def __init__(self, win):
        super().__init__(win)
        self._win = win
        self._dir = glass_hypr_dir()
        self._title = ''
        self._round = 0
        self._busy = False
        self._again = _GTimer(self)
        self._again.setSingleShot(True)
        self._again.setInterval(0)
        self._again.timeout.connect(self._begin)
        self.answered.connect(self._settle)
        self.reloaded.connect(self.check)
        win.installEventFilter(self)
        if self._dir:
            _GThread.Thread(target=self._listen, daemon=True).start()

    def check(self):
        self._again.start()

    def eventFilter(self, obj, ev):
        if obj is self._win and ev.type() in (_GEvent.Show, _GEvent.WindowActivate):
            self.check()
        return False

    def _begin(self):
        if _GGuiApp.platformName() == 'windows':
            frosted, why = _glass_windows_ask(self._win, flat_is_dark())
            self._settle(frosted, why, (self._round, None, False, 1.0))
            return
        if not self._dir:
            self._settle(False, 'the desktop is not Hyprland or Windows',
                         (self._round, None, False, 1.0))
            return
        self._round += 1
        self._title = self._win.windowTitle()
        _GThread.Thread(target=self._ask, args=(self._round,), daemon=True).start()

    def _ask(self, rnd):
        folder, pid = self._dir, _GOs.getpid()
        address = ''
        none = (rnd, None, False, 1.0)
        for _ in range(15):                 # a window is listed once it is mapped
            clients = glass_hypr_ask('j/clients', folder)
            if clients is None:
                self.answered.emit(False, 'the desktop did not answer', none)
                return
            address = glass_find_window(clients, pid, self._title)
            if address:
                break
            _GThread.Event().wait(0.2)
        if not address:
            self.answered.emit(False, 'the desktop does not list this window', none)
            return
        blur = glass_hypr_ask('j/getoption decoration:blur:enabled', folder)
        nb = glass_hypr_ask(f'j/getprop address:{address} no_blur', folder)
        op = glass_hypr_ask(f'j/getprop address:{address} opaque', folder)
        if None in (blur, nb, op):
            self.answered.emit(False, 'the desktop did not answer', none)
            return
        frosted, why = glass_judge(blur, nb, op)
        finish, popups, floor = None, False, 1.0
        if frosted:
            finish = _glass_finish(folder)
            popups, floor = glass_judge_popups(
                glass_hypr_ask('j/getoption decoration:blur:popups', folder),
                glass_hypr_ask('j/getoption decoration:blur:popups_ignorealpha', folder))
        self.answered.emit(frosted, why, (rnd, finish, popups, floor))

    def _settle(self, frosted, why, answer):
        rnd, finish, popups, floor = answer
        if rnd != self._round:
            return                          # an older question, overtaken
        popups = frosted and popups
        refloor = floor != _GLASS['popup_floor']
        changed = (frosted != _GLASS['frosted'] or why != _GLASS['why']
                   or popups != _GLASS['popups'] or refloor)
        _GLASS['frosted'], _GLASS['why'] = frosted, why
        _GLASS['popups'], _GLASS['popup_floor'] = popups, floor
        if changed:
            _glass_log(('frosted' if frosted else 'solid') + f' -- {why}; pop-ups '
                       + (f'frosted, floor {floor:g}' if popups else 'solid'))
        # What the next start wears from its first frame (JAN-1157).
        glass_remember(frosted=frosted, popups=popups, floor=floor,
                       **({'finish': finish} if frosted else {}))
        bw = _GLASS['backdrop_watch']
        if bw is not None and frosted:
            bw.set_finish(finish)
        _glass_update(force=refloor and _FLAT_GLASS['popups'])  # the pop-ups' fill moved

    def _listen(self):
        """Hyprland's event socket: a settings re-read can take the frost away."""
        try:
            with _GSocket.socket(_GSocket.AF_UNIX, _GSocket.SOCK_STREAM) as s:
                s.connect(_GOs.path.join(self._dir, '.socket2.sock'))
                buf = b''
                while True:
                    part = s.recv(4096)
                    if not part:
                        return
                    buf += part
                    while b'\n' in buf:
                        line, buf = buf.split(b'\n', 1)
                        if line.startswith(b'configreloaded>>'):
                            self.reloaded.emit()
        except (OSError, RuntimeError):
            return


def glass_wallpaper_path(config_home=None):
    """The desktop shell's wallpaper (illogical-impulse's `background.wallpaperPath`,
    a video's thumbnail for a video); '' when the shell or the key is not there."""
    home = config_home or _GOs.environ.get('XDG_CONFIG_HOME') or _GOs.path.expanduser('~/.config')
    try:
        with open(_GOs.path.join(home, 'illogical-impulse', 'config.json'), encoding='utf-8') as fh:
            bg = _GJson.load(fh).get('background', {})
    except (OSError, ValueError, AttributeError):
        return ''
    path = bg.get('wallpaperPath') or ''
    if path.lower().endswith(('.mp4', '.webm', '.mkv', '.avi', '.mov')):
        return bg.get('thumbnailPath') or ''
    return path


def glass_wallpaper_cells(path, screen):
    """The wallpaper as the screen shows it -- cover and crop -- in GLASS_CELL_PX cells."""
    img = _GImage(path)
    if img.isNull() or screen.isEmpty():
        return []
    cells = _GSize(max(1, screen.width() // GLASS_CELL_PX), max(1, screen.height() // GLASS_CELL_PX))
    cov = img.scaled(cells, _GQt.KeepAspectRatioByExpanding, _GQt.SmoothTransformation)
    crop = cov.copy((cov.width() - cells.width()) // 2, (cov.height() - cells.height()) // 2,
                    cells.width(), cells.height()).convertToFormat(_GImage.Format_RGB32)
    out = []
    for y in range(crop.height()):
        for x in range(crop.width()):
            c = _GColor(crop.pixel(x, y))
            out.append((c.red(), c.green(), c.blue()))
    return out


class _GlassBackdrop(_GObject):
    """Keeps the backdrop the readability floor is worked out against current:
    the wallpaper from the shell's settings, measured off the main thread, again
    when the settings file, the picture, or the frost's finish changes."""
    measured = _GSignal(object, str)

    def __init__(self, win, finish=None):
        super().__init__(win)
        self._win = win
        self._finish = finish               # last run's, until the desktop says
        self._cells, self._from = [], ''
        self._pending = False
        self._watch = _GWatcher(self)
        self._watch.fileChanged.connect(self._bump)
        self._watch.directoryChanged.connect(self._bump)
        self._settle = _GTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(300)
        self._settle.timeout.connect(self.reload)
        self.measured.connect(self._apply)
        self.reload()

    def _bump(self, *_):
        self._settle.start()

    def set_finish(self, finish):
        if finish != self._finish:
            self._finish = finish
            self._publish()

    def reload(self):
        home = _GOs.environ.get('XDG_CONFIG_HOME') or _GOs.path.expanduser('~/.config')
        settings = _GOs.path.join(home, 'illogical-impulse', 'config.json')
        path = glass_wallpaper_path(home)
        want = {p for p in (settings, _GOs.path.dirname(settings), path) if p and _GOs.path.exists(p)}
        have = set(self._watch.files()) | set(self._watch.directories())
        for gone in have - want:
            self._watch.removePath(gone)
        for fresh in want - have:
            self._watch.addPath(fresh)
        screen = (self._win.screen() or _GGuiApp.primaryScreen())
        size = screen.size() * screen.devicePixelRatio() if screen is not None else _GSize()
        if not path:
            self._apply([], 'no wallpaper in the shell\'s settings')
            return
        self._pending = True
        _GThread.Thread(target=lambda: self.measured.emit(
            glass_wallpaper_cells(path, size), path), daemon=True).start()

    def _apply(self, cells, source):
        self._cells, self._from = cells, source
        self._pending = False
        self._publish()

    def _publish(self):
        backdrop = glass_backdrop(self._cells, self._finish)
        measured = bool(self._cells and self._finish)
        _GLASS['backdrop_from'] = (self._from if measured
                                   else f'the worst case ({self._from or "no wallpaper"}'
                                        f'{"" if self._finish else ", frost finish not read"})')
        if self._pending:
            return                          # the wallpaper is still being measured
        if measured:
            glass_remember(backdrop=backdrop)   # for the next start's first frame
        if backdrop == _GLASS['backdrop']:
            _glass_log(f'backdrop from {_GLASS["backdrop_from"]}, as the window wears it')
            return
        _GLASS['backdrop'] = backdrop
        _GLASS['gen'] += 1
        _glass_log(f'backdrop from {_GLASS["backdrop_from"]}')
        if glass_painting():
            _FLAT_GLASS['gen'] += 1
            theme_repolish()
            self._win.update()


# ------------------------------------------------------------------ set-up

def glass_prepare(app, photographing=False):
    """Call once, after the QApplication and before the main window: names the
    app's entry in the settings file and puts the Glass switch beside Light /
    Dark / Follow desktop in every Appearance menu."""
    _GLASS['app'] = app
    _GLASS['photographing'] = bool(photographing)
    if _glass_menu not in THEME_HOOKS['menu']:
        THEME_HOOKS['menu'].append(_glass_menu)
        THEME_HOOKS['palette'].append(_glass_palette_hook)
        THEME_HOOKS['repolish'].append(_glass_own_window_sheet)
    _FLAT_GLASS['tail'] = _glass_tail


def glass_is_popup(w):
    """Whether `w` is a pop-up that wears glass with the desktop's pop-ups: a
    menu, a combo box's list or a tooltip, each a window of its own."""
    if w is None or not w.isWindow():
        return False
    if isinstance(w, _GMenu):
        return True
    # Qt's own classes, with no public type to test for.
    return w.metaObject().className() in ('QTipLabel', 'QComboBoxPrivateContainer')


class _GlassPopups(_GObject):
    """Makes every pop-up see-through before its window exists (JAN-1157), so it
    can wear glass whenever the desktop frosts pop-ups. A see-through pop-up
    whose sheet says solid looks exactly as it did; one whose window was made
    first could never be glass. On the application, because a pop-up has no
    window to watch until it is too late."""

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == _GEvent.Polish:
            if obj.isWidgetType() and glass_is_popup(obj):
                _glass_popup_see_through(obj)
        elif t == _GEvent.Paint and _FLAT_GLASS['popups'] and obj.isWidgetType() \
                and obj.testAttribute(_GQt.WA_TranslucentBackground) \
                and obj.metaObject().className() in ('QComboBoxPrivateContainer', 'QTipLabel'):
            # The fill, once. A combo list's container paints nothing else (its
            # list is clear over it and paints its own rows); a tooltip goes on
            # to paint its text over it.
            (r, g, b), a = glass_layers()['_popup']
            p = _GPainter(obj)
            p.setCompositionMode(_GPainter.CompositionMode_Source)
            p.fillRect(obj.rect(), _GColor(int(r), int(g), int(b), round(a * 255)))
            p.end()
            return obj.metaObject().className() == 'QComboBoxPrivateContainer'
        elif t == _GEvent.ChildAdded and isinstance(obj, _GCombo):
            # A combo box's list is a window the combo adopts while it is still
            # being built, before anything polishes it, and creates the moment
            # it is first shown.
            child = ev.child()
            if child is not None and child.isWidgetType() \
                    and child.windowType() == _GQt.Popup:
                _glass_popup_see_through(child)
        return False


def _glass_popup_see_through(w):
    if not w.testAttribute(_GQt.WA_WState_Created) \
            and not w.testAttribute(_GQt.WA_TranslucentBackground):
        w.setAttribute(_GQt.WA_TranslucentBackground, True)


def _glass_watch_popups():
    """Start making pop-ups see-through (JAN-1157), and make see-through the ones
    already built whose windows do not exist yet. Once the window has painted
    its first frame, because nothing can pop up before it, and the application
    filter costs every event a call into Python: half a second of PAINTcanvas's
    start on Jan's machine when it was there from the constructor on."""
    if _GLASS['popup_watch'] is not None:
        return
    app = _GApp.instance()
    _GLASS['popup_watch'] = _GlassPopups(app)
    app.installEventFilter(_GLASS['popup_watch'])
    for w in app.allWidgets():
        if glass_is_popup(w):
            _glass_popup_see_through(w)


def glass_install(win):
    """Make `win` see-through if glass is wanted and could work. The first thing
    the main window's constructor does (JAN-1157), for two reasons:

    * A window can only be made see-through before its native window exists,
      and a constructor can make it -- `restoreGeometry` does, on Wayland, which
      kept WEBcreator and PAINTcanvas solid whatever the desktop said.
    * The window wears what the desktop last said from before any of its
      widgets are built, so the first frame is glass (or solid) already and
      nothing is restyled once it is on the screen. The desktop is asked again
      as soon as it can be, and an answer that differs wins.

    Otherwise the window is left exactly as it is today, and switching Glass on
    says it starts at the next launch. Only the first main window of a run is
    glass; calling it again, on it or any other, does nothing.
    """
    if _GLASS['window'] is not None:
        return win
    _GLASS['window'] = win
    if not glass_wanted():
        _GLASS['why'] = 'glass is off'
        return win
    why = glass_why_unavailable()
    if why or win.internalWinId():
        _GLASS['why'] = why or 'the window already existed'
        _glass_log(f'solid -- {_GLASS["why"]}')
        return win
    win.setAttribute(_GQt.WA_TranslucentBackground, True)
    _GLASS['see_through'] = True
    win._glass_sheet = _GlassSheet(win)
    win.installEventFilter(win._glass_sheet)
    said = glass_desktop_said()
    if said.get('frosted') and said.get('backdrop'):
        _GLASS['backdrop'] = said['backdrop']
    _GLASS['backdrop_watch'] = _GlassBackdrop(win, said.get('finish') if said.get('frosted') else None)
    if said.get('frosted'):
        _GLASS['frosted'] = True
        _GLASS['popups'] = said['popups']
        _GLASS['popup_floor'] = said['floor']
        _GLASS['why'] = 'the desktop has not said yet; frosted, as it said last time'
        _glass_log('starting frosted, as the desktop last said; pop-ups '
                   + ('frosted' if said['popups'] else 'solid'))
        _glass_update()
    _GLASS['watch'] = _GlassFrost(win)
    return win


def glass_assume_frosted_for_tests(win, frosted=True, popups=False, floor=0.6):
    """Tests only: an offscreen window that is see-through and 'frosted', and
    its pop-ups frosted too when `popups`, at the desktop's `floor`."""
    _GLASS['assume_desktop'] = True
    if not _GLASS['see_through']:
        win.setAttribute(_GQt.WA_TranslucentBackground, True)
        _GLASS['see_through'] = True
        _GLASS['window'] = win
        win._glass_sheet = _GlassSheet(win)
        win.installEventFilter(win._glass_sheet)
    _glass_watch_popups()
    refloor = floor != _GLASS['popup_floor']
    _GLASS['frosted'] = frosted
    _GLASS['popups'] = frosted and popups
    _GLASS['popup_floor'] = floor
    _GLASS['why'] = 'assumed by a test'
    _glass_update(force=refloor)
'''

# =============================================================================
# The ratchet.
# =============================================================================

#: Sites that still have to be flattened, per spec section 6 steps 3-6. Counted,
#: not listed, because the point is only that the number falls.
#:
#:   outline   1px solid palette(mid|dark|shadow) and the rgba() borders that
#:             imitate a shadow -- spec R3. 45 of these were palette(mid); this
#:             counts the other two roles and the fake shadows as well.
#:   bevel     StyledPanel / Sunken / Raised / Box / HLine / VLine -- spec R2
#:   radius    a border-radius that is not 0 or 6 -- spec R5. A pill is the
#:             third token and is never a literal: `flat_pill(px)` works it out
#:             from the box, because Qt drops an over-large radius rather than
#:             clamping it the way CSS does (JAN-216)
#:   gradient  a QLinearGradient in one of the three CHROME functions -- spec R1
#:   scrollbar a QScrollBar rule spelt out in an app's own sheet. The suite had
#:             one, and the other six apps were left with Fusion's box and
#:             steppers, which is what Jan objected to on 4 December. A scroll
#:             bar is `flat_scroll`'s now -- one application-wide sheet -- so a
#:             bar styled by hand is either a second answer to the same question
#:             or a bar escaping the look.
#:   menubar   a QMenuBar rule spelt out in an app's own sheet, for the same
#:             reason and with a sharper edge to it (JAN-218): DIGITALartist had
#:             `QMenuBar{background:palette(window)}` written out by hand, which
#:             fixed its fill and nothing else -- the accent behind every open
#:             menu stayed `darkly`'s green, in both schemes, because the style
#:             puts a whole palette on that bar and a fill cannot put one back.
#:             So a hand-written rule here is not just a second answer, it is a
#:             second answer that looks finished. `flat_menubar` is the only one.
#: Steps 3-6 landed on 4 December, so this is a table of zeroes -- which is the
#: point: every site the spec counted has been through the sweep, and the
#: handful that keep a line keep it by name in OUTLINE_EXEMPT rather than by
#: being left in a budget nobody re-reads. It stays a two-way ratchet all the
#: same, so a new chrome gradient, bevel, stray radius or panel outline fails
#: here, and a partial sweep in some future app can record a budget again.
REMAINING = {
    "collectionofapps": {"outline": 0, "bevel": 0, "radius": 0, "gradient": 0, "scrollbar": 0, "menubar": 0},
    "digitalartist": {"outline": 0, "bevel": 0, "radius": 0, "gradient": 0, "scrollbar": 0, "menubar": 0},
    "draw": {"outline": 0, "bevel": 0, "radius": 0, "gradient": 0, "scrollbar": 0, "menubar": 0},
    "movie": {"outline": 0, "bevel": 0, "radius": 0, "gradient": 0, "scrollbar": 0, "menubar": 0},
    "pagecreator": {"outline": 0, "bevel": 0, "radius": 0, "gradient": 0, "scrollbar": 0, "menubar": 0},
    "paint": {"outline": 0, "bevel": 0, "radius": 0, "gradient": 0, "scrollbar": 0, "menubar": 0},
    "webcreator": {"outline": 0, "bevel": 0, "radius": 0, "gradient": 0, "scrollbar": 0, "menubar": 0},
}

#: The kit calls each rule of the look is applied through, and what they are
#: called. Counted per app and allowed only to grow: a surface that stops going
#: through the kit is a surface that has gone back to drawing its own chrome,
#: which is how this decays.
#:
#:   list     R4, an item view as one unbroken fill
#:   tabs     R6 on a tab bar -- the "tab bar on the right" from the screenshot
#:   toolbar  R6/R7, chromeless until hovered, labels under icons
#:   header   R8, a panel header as a flat strip with no rule under it
#:   hint     JAN-535 item 6, the line of hint and readout at the base of the
#:            window, on the bars' grey and with no seam above its own text.
#:            CREATORsuite is a launcher with no status bar, so its 0 is the
#:            honest figure the way its `menubar` 0 is
#:   card     R2/R3/R5, a tone step and a card radius instead of a 1px box
#:   swatch   R10, the documented exception: a swatch keeps its hairline
#:   desk     the stage a document floats on, for the scroll areas Qt draws
#:            (`flat_desk`) and the widgets that paint themselves
#:            (`flat_desk_colour`). A desk that goes back to
#:            `window().darker(112)` or to `palette(mid)` is a desk that has gone
#:            back to being invisible on Jan's scheme -- dL* 0.31 and the wrong
#:            way round respectively, both measured on JAN-208 -- and one spelt
#:            `flat_tone(-1)` is the light-end collapse of JAN-217 written out by
#:            hand. There is one function for this and it takes the paper into
#:            account; there is no shorter way to say it that is correct.
#:            MOVIEeditor's `letterbox_desk` counts here too (JAN-219). It is
#:            that app's own wrapper round `flat_desk(paper=LETTERBOX)` -- the
#:            suite's one document that is black rather than white -- and its
#:            four previews are four calls to it, so counting only the single
#:            `flat_desk` inside it would let three of them be deleted without
#:            the ratchet moving.
#:            PAINTcanvas's `canvas_desk` / `canvas_desk_colour` count here too
#:            (JAN-757), and they are the one case where a desk deliberately does
#:            *not* follow the desktop: Jan asked for "dark grey in both
#:            light/dark modes" because a picture's colours are read against the
#:            desk, so a desk that is #000000 under one scheme and #e5e5e5 under
#:            the other shows him the same photograph two different ways. That is
#:            an argument about the document, which is the argument the rest of
#:            this rule is made of, so it belongs in the count rather than outside
#:            it -- its tone is `CANVAS_DESK` and the floors it has to clear are
#:            still DESK_MIN_DL off the paper and LADDER_MIN_DL off the window,
#:            measured in that constant's own note.
#:   menubar  the one surface a third-party Qt style takes off the suite
#:            (`flat_menubar`, JAN-218). Six apps have a menu bar and all six
#:            have to go through it; the launcher has none, so its 0 is the
#:            honest figure and not an omission.
RATCHET = {
    "list": ("flat_list",),
    "tabs": ("flat_tabs",),
    "toolbar": ("flat_toolbar",),
    "header": ("flat_header", "flat_block_head"),
    "hint": ("flat_hint",),
    "card": ("flat_card",),
    "swatch": ("flat_swatch",),
    "desk": ("flat_desk", "flat_desk_colour", "letterbox_desk",
             "canvas_desk", "canvas_desk_colour"),
    "scroll": ("flat_scroll",),
    "menubar": ("flat_menubar",),
    "dock": ("flat_dock_titlebar", "flat_dock_separators",
             "flat_dock_panel_menu", "flat_splitter"),
}

#: How many of each the app has. `list` is lower than the number of lists it
#: covers, because PAGEdesigner's and WEBcreator's tree/master/layer panels go
#: through one `_plainify()`, which is one call -- which is also why a list left
#: out of that call stays invisible to this number until someone measures the
#: real window, and two of WEBcreator's were until JAN-365 (a dock list reached
#: Jan at 17px, the bare font height, while its neighbours were at 38px). Those
#: two call `flat_list` directly, so the ratchet holds them. MOVIEeditor's `desk`
#: of 6 is higher than its five desk surfaces, because `letterbox_desk` is
#: counted at its four call sites *and* at the `flat_desk` inside it; a ratchet
#: only has to be stable and one-way, and the alternative lets three of the four
#: go unnoticed.
#:
#: `dock` is 3 or 4 per docked app and 0 for the two with no panels at all:
#: `flat_dock_titlebar` is one call inside each app's own `_dock()`/`dock()`
#: helper and therefore covers every panel the app has (15, 12, 3, 14, 14), plus
#: one `flat_dock_separators`, one `flat_dock_panel_menu`, and a `flat_splitter`
#: for the three apps that own a QSplitter. DIGITALartist is a single central
#: canvas and CREATORsuite is a frameless launcher -- `tools/check-dock-chrome.py`
#: records that decision, and this 0 is the same decision counted (JAN-752).
#:
#: Every app's `toolbar` went up by exactly one on 18 December 2026, including
#: the two that had none: that is the guide window's bar (JAN-740). The guide
#: viewer kit is its own stamped block and this count takes only the *flat* kit
#: out, so the bar is counted once per app -- which is the honest reading. There
#: is one guide window, it has one bar, and the bar is flattened in all seven.
#:
#: `paint`'s `swatch` went 5 -> 6 on 19 December 2026: the Colour tab gained the
#: *background* half of X8's colour pair (JAN-816), and a plate showing the
#: colour it is is exactly what `flat_swatch` is for.
#:
#: `draw`'s `list` and `header` each went 2 -> 3 on 20 December 2026: the left tabs
#: got the 'How to' panel back (JAN-753), which is a list of jobs under a block
#: heading -- one more surface through `flat_list`, one more through
#: `flat_block_head`, which is this ratchet pointing the way it is supposed to.
#:
#: `movie`'s `list` and `header` each went 1 -> 2 on 24 December 2026 for the same
#: reason: MOVIEeditor's left tabs gained a 'How to' panel (JAN-1007).
#:
#: `paint`'s `list` and `header` each went 3 -> 4 on 24 December 2026 for the same
#: reason: PAINTcanvas's left tabs gained a 'How to' panel (JAN-1008).
#:
#: `webcreator`'s `tabs` and `header` each went 1 -> 2 on 24 December 2026: its
#: How to became a left tab beside Assets, with a block heading (JAN-1009), and
#: that left tab bar is flattened on its own, without the studio bar's arrows.
APPLIED = {
    "collectionofapps": {"list": 2, "tabs": 0, "toolbar": 1, "header": 2, "hint": 0, "card": 0, "swatch": 0, "desk": 0, "scroll": 1, "menubar": 0, "dock": 0},
    "digitalartist": {"list": 2, "tabs": 0, "toolbar": 1, "header": 2, "hint": 0, "card": 0, "swatch": 3, "desk": 2, "scroll": 1, "menubar": 1, "dock": 0},
    "draw": {"list": 3, "tabs": 1, "toolbar": 4, "header": 3, "hint": 2, "card": 1, "swatch": 4, "desk": 3, "scroll": 1, "menubar": 1, "dock": 3},
    "movie": {"list": 2, "tabs": 1, "toolbar": 2, "header": 2, "hint": 1, "card": 2, "swatch": 0, "desk": 6, "scroll": 1, "menubar": 1, "dock": 4},
    "pagecreator": {"list": 2, "tabs": 1, "toolbar": 11, "header": 1, "hint": 1, "card": 2, "swatch": 2, "desk": 5, "scroll": 1, "menubar": 1, "dock": 4},
    "paint": {"list": 4, "tabs": 1, "toolbar": 4, "header": 4, "hint": 1, "card": 8, "swatch": 6, "desk": 4, "scroll": 2, "menubar": 1, "dock": 4},
    "webcreator": {"list": 4, "tabs": 2, "toolbar": 11, "header": 2, "hint": 1, "card": 2, "swatch": 2, "desk": 4, "scroll": 1, "menubar": 1, "dock": 3},
}

#: The three chrome gradients, by the function they are in. Every other
#: QLinearGradient in the suite is a document feature and is none of this
#: check's business: the gradient tool, object gradient fills, reflections,
#: feathering, the colour picker's hue/value ramps, title cards, video effects,
#: fill layers, the brush engine, and the audio meter (a signal, already exempt
#: under check-theme.py's contract).
CHROME = {
    ("paint", "_header"),
    ("movie", "_make_header"),
    ("movie", "_paint_clip"),
}

#: The palettes the ladder has to hold up on, as (name, window, text).
#:
#: Tone is the only thing separating surfaces in this look (spec section 2.1), so
#: a ladder whose rungs land on the same colour is not a style quibble -- it is
#: the panel and the list inside it merging into one field. sRGB is not linear in
#: lightness, so a fixed 6% step buys a different amount of visible separation
#: near black than it does in the middle, and these are the ends that matter.
#:
#: `window` here is what the theme kit's mapping actually resolves QPalette.Window
#: to, not the scheme's `background` -- since JAN-208 those are different roles,
#: and testing the one no app is handed is how the desk rung came to be measured
#: as collapsed after it had already been fixed. Every fixture entry is therefore
#: `surfaceContainer`/`onSurface` out of `tools/fixtures/` as the theme kit
#: resolves it, and the dark one is byte-for-byte Jan's own
#: ~/.local/state/caelestia/scheme.json.
#:
#: Both *arms of the Appearance control* are here as well, and that is JAN-217:
#: `auto` is one of three settings, and `light`/`dark` run the resolved palette
#: through `theme_mirror_palette`, which is a different palette and was never
#: measured. Jan's own Light arm -- mocha mirrored -- is the loudest failure the
#: desk has had, and it was invisible to this table while the table only carried
#: what `auto` resolves. Same for the `surfaceContainer`-less fallback, in both
#: polarities: falling back is only correct if the look survives it.
REFERENCE_PALETTES = (
    # his desktop scheme: scheme-dark.json surfaceContainer/onSurface (JAN-206/208)
    ("catppuccin mocha", "#0d0d0d", "#e5e1e7"),
    # the same scheme through the Appearance control's other two settings
    ("mocha, Light override", "#f2f2f2", "#1c181e"),
    ("mocha, no surfaceContainer", "#0a0a0a", "#e5e1e7"),
    ("Fusion grey", "#efefef", "#000000"),              # what a Qt app in his session gets
    ("MaterialYouLight", "#e9eaf4", "#1b1b1f"),         # spec rev 1's assumption
    ("Zoom dark, the screenshot", "#131619", "#ffffff"),
    # scheme-light.json surfaceContainer/onSurface -- the light fixture as resolved
    ("light fixture", "#fbebe1", "#221a14"),
    ("light fixture, Dark override", "#1e0e04", "#ebe3dd"),
    # and the same fixture with `surfaceContainer` deleted, so Window falls through
    # to surfaceContainerLow: the chain check-theme.py's probe 2a exercises, measured
    # here as well because falling back is only correct if the ladder survives it.
    ("light fixture, no surfaceContainer", "#fff1e8", "#221a14"),
    # And the bottom of the range itself (JAN-471). Not a fixture: a scheme that
    # carries `background` and nothing else resolves Window to pure #000000, which
    # is the scheme Jan was looking at when he called the header a black band --
    # and the one palette whose first rung the table never measured, because no
    # fixture carries it. It is where the 6% step has least to give, so it is the
    # row FLAT_LADDER_MIN_LSTAR exists for.
    ("pure #000000 (background only)", "#000000", "#ffffff"),
)

#: Minimum CIE L* between neighbouring rungs. 2.0 is about where a step across a
#: large flat field stops being visible; the rungs these palettes actually get
#: measure 2.7 to 6.9, so this fails on a collapse rather than on a tight fit.
LADDER_MIN_DL = 2.0

#: Minimum CIE L* between the desk and the paper on it, and the colour of the
#: paper. Both are the kit's FLAT_DESK_MIN_DL and FLAT_PAPER, restated here
#: because the guard must not take its floor from the thing it is checking; the
#: probe asserts the two agree. The argument for 8.0 is in the kit, beside the
#: constant.
DESK_MIN_DL = 8.0
PAPER = "#ffffff"

#: The kit's FLAT_LADDER_MIN_LSTAR, restated here for the same reason as
#: DESK_MIN_DL: the guard must not take the figure from the thing it is checking,
#: and the probe asserts the two agree. The argument for 6.0 is in the kit, beside
#: the constant. This is the one *absolute* lightness in the look, so it is the
#: one number here that is not a distance between two surfaces.
LADDER_MIN_LSTAR = 6.0

#: The rungs of the panel ladder: L1 panel+rows, L2 header or card, L3 field or
#: selected row, each measured against the one before it.
#:
#: -1 is not here any more, and that is JAN-217. It was added on JAN-208 as "L0
#: desk" once Window moved to `surfaceContainer` and the step had headroom under
#: it again -- but a bare -1 step is no longer what any desk is painted with, so
#: enforcing it would be policing a rung nothing uses while the surface that
#: replaced it went unmeasured. That is exactly how the light-end collapse got
#: in: L0 -> L1 on the light fixture is a healthy 3.80, and the pair that had to
#: separate -- desk against paper -- was the one pair nothing looked at. The desk
#: is now a row of its own, measured against the window *and* against the paper
#: (`desk_rows`), on every palette above.
LADDER_RUNGS = (0, 1, 2)

#: Everything the two subprocess probes measure against, as one argument. They
#: are separate programs (`--live` asserts, `--ladder` prints) working off the
#: same numbers, and a table passed to one and not the other is how the two come
#: to disagree about what the look is.
TABLE = json.dumps([[list(p) for p in REFERENCE_PALETTES], list(LADDER_RUNGS),
                    LADDER_MIN_DL, DESK_MIN_DL, PAPER, LADDER_MIN_LSTAR])

#: The hairlines that stay, each because tone cannot do its job, and named here
#: rather than silently skipped the way check-theme.py names paper. A swatch
#: goes through `flat_swatch`, which is inside the kit block and so is not the
#: app's line to answer for; these are the three that cannot.
OUTLINE_EXEMPT = (
    ("collectionofapps", "#popuproot",
     "a frameless window: this line is its only edge against the desktop"),
    ("pagecreator", "background:#ffffff;border:1px solid palette(dark)",
     "paper: a page thumbnail, which has an edge because paper does"),
)

OUTLINE = re.compile(r"1px solid palette\((?:mid|dark|shadow)\)"
                     r"|1px solid rgba\(\s*(?:0,\s*0,\s*0|255,\s*255,\s*255)")
BEVEL = re.compile(r"QFrame\.(?:StyledPanel|Sunken|Raised|Box|Panel|HLine|VLine)"
                   r"|Shape\.(?:StyledPanel|Box|HLine|VLine)")
RADIUS = re.compile(r"border-radius:\s*(\d+)px")

#: A QScrollBar rule spelt out by an app. One sheet styles the suite's scroll
#: bars and it is the kit's (`flat_scroll`); anything else is a second answer.
SCROLLBAR = re.compile(r"QScrollBar")

#: A QMenuBar rule spelt out by an app. `flat_menubar` is the only one, because a
#: menu bar needs its palette handed back and *kept* as well as its fill stated,
#: and a rule in a sheet cannot say that (JAN-218). The one the suite had --
#: DIGITALartist's `QMenuBar{background:palette(window)}` -- is why this is a
#: ratchet and not a note: it fixed the fill, so the app looked done, and left
#: the accent behind every open menu on `darkly`'s green.
MENUBAR = re.compile(r"QMenuBar")

#: FLAT_R_FLUSH and FLAT_R_CARD, as the kit defines them. FLAT_R_PILL is *not*
#: here, and that is JAN-216: 999 is the CSS idiom, where a browser clamps an
#: over-large radius to half the box and hands you a pill -- Qt drops the
#: rounding instead and draws a square corner. So a pill in app chrome is
#: `flat_pill(px)`, which is resolved at runtime and leaves no literal in the
#: sheet for `RADIUS` to find; a literal that is neither of these two tokens is
#: a radius nobody has measured against a box, and 999 is the one that looks
#: most like it has been.
RADIUS_OK = {0, 6}

#: The kit's pill token, repeated so a sheet that spells it out can be told what
#: it has actually asked Qt for.
FLAT_R_PILL = 999

#: R4, and not negotiable at any step: a list that stripes itself is not one
#: unbroken fill, and a row -- or a tab, which is the same thing stood on its
#: side -- with a box round it is not a row in this look.
ZEBRA = re.compile(r"setAlternatingRowColors\(\s*True\s*\)|alternate-background-color")
SEL_BOX = re.compile(r"::(?:item|tab):(?:selected|hover|checked)\s*\{[^}]*"
                     r"border\s*:\s*(?!none)")


def source(app: str) -> str:
    """The app's source, without its glass kit: the glass block is glass-only
    chrome and is checked on its own (`glass_faults`), so the solid-mode sweep
    below measures exactly what it measured before glass existed."""
    text = (ROOT / "apps" / app / f"{app}.py").read_text(encoding="utf-8", errors="ignore")
    if GLASS_BEGIN in text and GLASS_END in text:
        head, rest = text.split(GLASS_BEGIN, 1)
        text = head + rest.split(GLASS_END, 1)[1]
    return text


def glass_block(text: str) -> str | None:
    """The app's copy of the glass kit, or None if it has not been stamped in."""
    if GLASS_BEGIN not in text or GLASS_END not in text:
        return None
    return text.split(GLASS_BEGIN, 1)[1].split(GLASS_END, 1)[0].strip("\n") + "\n"


def glass_tokens_kit() -> dict:
    """GLASS_TOKENS as the glass kit states it, read without importing Qt."""
    tree = ast.parse(GLASS)
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "GLASS_TOKENS":
            return ast.literal_eval(node.value)
    raise SystemExit("check-flat: GLASS has no GLASS_TOKENS")


def glass_faults(pd: str | None = None) -> list[str]:
    """Glass, statically: the same block in the four apps, none in the other three,
    and its table the shared one -- spec/glass-tokens.json and, with --pd,
    PAGEdesigner's own spec/tokens.json."""
    faults = []
    for app in APPS:
        text = (ROOT / "apps" / app / f"{app}.py").read_text(encoding="utf-8", errors="ignore")
        block = glass_block(text)
        if app not in GLASS_APPS:
            if block is not None:
                faults.append(f"{app}: carries the glass kit but is not in GLASS_APPS")
            continue
        if block is None:
            faults.append(f"{app}: no glass kit -- run tools/check-flat.py --write")
        elif block != GLASS:
            faults.append(f"{app}: its copy of the glass kit has drifted from "
                          f"tools/check-flat.py -- run --write")
        if text.find(GLASS_BEGIN) < text.find(END):
            faults.append(f"{app}: the glass kit must come after the flat kit")
        # JAN-1157: the constructor's first line, or the window can exist before it
        # (restoreGeometry makes it, on Wayland) and the widgets are built solid.
        if not re.search(r"    def __init__\(self\):\n        super\(\).__init__\(\)\n(?:        #.*\n)*"
                         r"        glass_install\(self\)\n", text):
            faults.append(f"{app}: glass_install(self) is not the first thing its main "
                          f"window's constructor does after super().__init__() (JAN-1157)")
        if re.search(r"glass_install\(\w+\(\)\)", text):
            faults.append(f"{app}: glass_install() wraps a built window; it must run inside "
                          f"the constructor, before the window can exist (JAN-1157)")
    table = json.loads(GLASS_TABLE.read_text(encoding="utf-8"))["glass"]
    kit = glass_tokens_kit()
    for theme in ("light", "dark"):
        want = {k[len("--glass-"):]: v for k, v in table[theme].items()}
        if set(want) != set(kit[theme]):
            faults.append(f"glass: {theme} layers {sorted(kit[theme])} are not "
                          f"{GLASS_TABLE.name}'s {sorted(want)}")
            continue
        for name, row in want.items():
            tint = None if row["tint"].startswith("--") else row["tint"]
            if tuple(kit[theme][name]) != (tint, row["solidity"]):
                faults.append(f"glass: {theme} {name} is {kit[theme][name]} in the kit, "
                              f"({tint!r}, {row['solidity']}) in {GLASS_TABLE.name}")
    if pd:
        pdt = Path(pd) / "spec" / "tokens.json"
        try:
            theirs = json.loads(pdt.read_text(encoding="utf-8"))["glass"]
        except (OSError, ValueError, KeyError) as e:
            faults.append(f"glass: cannot read PAGEdesigner's table at {pdt}: {e}")
        else:
            if theirs != table:
                faults.append(f"glass: {GLASS_TABLE.name} is not PAGEdesigner's "
                              f"spec/tokens.json `glass` object any more")
    return faults


def kit_block(text: str) -> str | None:
    """The app's copy of the kit, or None if it has not been stamped in."""
    if BEGIN not in text or END not in text:
        return None
    return text.split(BEGIN, 1)[1].split(END, 1)[0].strip("\n") + "\n"


def stylesheets(app: str):
    """Every string handed to setStyleSheet in the app, with its line.

    Borrowed from check-theme.py rather than reimplemented, so "what counts as a
    stylesheet" has one answer in this repo and not two. It matters more here
    than it looks: WEBcreator and PAGEdesigner carry kilobytes of *generated
    site* CSS, full of border-radius and 1px borders, and a sheet rule applied
    to the whole file would be measuring Jan's web pages instead of his windows.
    Documents are exempt (spec R10): flatten the window, never the work.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("_check_theme", ROOT / "tools" / "check-theme.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.sheets(str(ROOT / "apps" / app / f"{app}.py"))


def live(app: str) -> list[str]:
    """Import the app and actually use its kit, in a subprocess.

    Reading the kit proves it is the same text in seven files; it does not prove
    the text works. The first version of `flat_restyle` recursed until Python gave
    up -- setting a stylesheet makes Qt re-resolve the widget's palette, which it
    announces with the very PaletteChange the restyle was listening for -- and
    nothing static was ever going to see that. So: a real QApplication, a real
    list, and the ladder asked to step both ways.

    A subprocess because a QApplication is a once-per-process thing and there are
    seven apps to import. Qt's offscreen platform, because an agent run has no
    display and the installed apps must not be assumed either.
    """
    import subprocess
    probe = r'''
import importlib.util, json, os, sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import (QApplication, QListWidget, QMainWindow, QTreeWidget,
                               QTableWidget)
from PySide6.QtGui import QPalette, QColor
app = QApplication(['check-flat'])
spec = importlib.util.spec_from_file_location('appmod', sys.argv[1])
mod = importlib.util.module_from_spec(spec); sys.modules['appmod'] = mod
spec.loader.exec_module(mod)
palettes, rungs, min_dl, desk_min_dl, paper, min_lstar = json.loads(sys.argv[2])


def use(window, text):
    p = QPalette()
    for grp in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        p.setColor(grp, QPalette.Window, QColor(window))
        p.setColor(grp, QPalette.WindowText, QColor(text))
    app.setPalette(p)


def lstar(c):
    """CIE L* of a QColor. A step in sRGB is not a step in lightness, which is
    the whole reason the ladder has to be measured and not just counted."""
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    y = 0.2126 * lin(c.red()) + 0.7152 * lin(c.green()) + 0.0722 * lin(c.blue())
    return 116 * (y ** (1 / 3)) - 16 if y > 0.008856 else 903.3 * y

# R4: every kind of item view the suite uses comes back frameless and styled.
for w in (QListWidget(), QTreeWidget(), QTableWidget(2, 2)):
    mod.flat_list(w)
    assert 'QAbstractItemView' in w.styleSheet(), 'flat_list left no sheet'
    assert 'border:none' in w.styleSheet(), 'flat_list left a border'

# R6/R7/R8 and the cards: each helper paints what it says it paints, and none of
# them leaves a border anywhere -- which is the one thing every rule here agrees
# on. The swatch is the documented exception and is checked for the opposite.
from PySide6.QtWidgets import QLabel, QTabBar, QToolBar, QToolButton
from PySide6.QtCore import Qt as _Qt
bar = QToolBar()
mod.flat_toolbar(bar, labels=True)
assert bar.toolButtonStyle() == _Qt.ToolButtonTextUnderIcon, 'R7: labels not under icons'
assert 'QToolBar::separator{background:transparent' in bar.styleSheet(), 'R6: separator'
mod.flat_toolbar(bar, labels=False)
assert bar.toolButtonStyle() == _Qt.ToolButtonIconOnly, 'labels=False did not stick'
tabs = mod.flat_tabs(QTabBar())
assert '::tab:selected' in tabs.styleSheet(), 'flat_tabs left no selected rule'
hdr = mod.flat_header(QLabel('Layers'))
assert hdr.objectName() and ('#' + hdr.objectName()) in hdr.styleSheet(), 'header id'
card = mod.flat_card(QLabel())
assert f'border-radius:{mod.FLAT_R_CARD}px' in card.styleSheet(), 'card radius'
for w in (bar, tabs, hdr, card):
    assert 'solid' not in w.styleSheet(), f'{type(w).__name__} kept an outline'
sw = mod.flat_swatch(QToolButton(), '#4b6723')
assert 'background:#4b6723' in sw.styleSheet() and '1px solid palette(mid)' in sw.styleSheet(), (
    'a swatch is the colour it is, with the one hairline the look keeps')
# ...and re-stating a sheet neither stacks event filters nor stops following the
# desktop, which is what lets a card restate itself on every selection change.
card2 = QLabel()
mod.flat_card(card2, 3)
mod.flat_card(card2, 2)
assert len([c for c in card2.children() if isinstance(c, type(card2._flat_restyler))]) == 1, (
    'flat_restyle stacked a second restyler')

# The desk, on the scheme Jan actually has: mocha's own `background`, and never
# the clamped near-nothing `darker()` used to give. Spelt as the colour and not
# as a margin, because this is the one the screenshot was pointed at -- and
# because it is how JAN-217 proves it changed nothing on the dark side.
from PySide6.QtWidgets import QScrollArea, QWidget
use('#0d0d0d', '#e5e1e7')
assert mod.flat_desk_colour().name() == '#000000', (
    f'the desk on mocha is {mod.flat_desk_colour().name()}, not the scheme background')
for w, want in ((QScrollArea(), 'QAbstractScrollArea{background:#000000;'),
                (QWidget(), 'background:#000000;')):
    mod.flat_desk(w)
    assert w.styleSheet().startswith(want), f'flat_desk left {w.styleSheet()!r}'
# and it reads the widget's own palette, not just the application's
solo = QWidget()
p = QPalette()
p.setColor(QPalette.Window, QColor('#131619')); p.setColor(QPalette.WindowText, QColor('#ffffff'))
solo.setPalette(p)
assert mod.flat_desk_colour(solo).name() == '#05080b', (
    f'flat_desk_colour ignored the widget palette: {mod.flat_desk_colour(solo).name()}')
# The light arm of the same control, which is what JAN-217 was: mirroring mocha
# puts Window at #f2f2f2, 13/255 off white, so "one step away from the text" used
# to clamp to #ffffff and the page had no edge at all. Named as a colour for the
# same reason as the dark one.
use('#f2f2f2', '#1c181e')
assert mod.flat_desk_colour().name() == '#e5e5e5', (
    f'the desk on the mirrored Light arm is {mod.flat_desk_colour().name()}; '
    f'#ffffff is the collapse JAN-217 fixed and the page edge goes with it')
# and the floors the kit works to are the floors this file is checking against
assert mod.FLAT_PAPER == paper, f'the kit calls paper {mod.FLAT_PAPER}, not {paper}'
assert mod.FLAT_DESK_MIN_DL == desk_min_dl, (
    f'the kit works to dL* {mod.FLAT_DESK_MIN_DL} off the paper, this file to {desk_min_dl}')
assert mod.FLAT_TONE_MIN_DL == min_dl, (
    f'the kit works to dL* {mod.FLAT_TONE_MIN_DL} between surfaces, this file to {min_dl}')
assert mod.FLAT_LADDER_MIN_LSTAR == min_lstar, (
    f'the kit floors the ladder at L* {mod.FLAT_LADDER_MIN_LSTAR}, this file at {min_lstar}')
# and the kit's own L* agrees with the one measuring it, to a rounding error
for probe_col in ('#000000', '#0d0d0d', '#808080', '#f2f2f2', '#ffffff', '#fbebe1'):
    assert abs(mod.flat_lstar(probe_col) - lstar(QColor(probe_col))) < 1e-9, (
        f'flat_lstar disagrees with the guard on {probe_col}')

# Section 2.1: tone is the only thing telling two surfaces apart, so every rung
# flat_list() paints has to be visibly clear of its neighbour on every palette the
# suite can be handed -- including the pure black one Jan's own scheme supplies.
for name, window, text in palettes:
    use(window, text)
    # Off the ladder's own base rather than off the raw window, because that is
    # what the apps paint: `flat_tone` counts from `flat_ladder_base` (JAN-471),
    # and a ladder measured from somewhere the kit does not start is the mistake
    # the desk rung made on JAN-217.
    seen = [(n, mod.flat_step(mod.flat_ladder_base(), n)) for n in rungs]
    for (a, lo), (b, hi) in zip(seen, seen[1:]):
        d = abs(lstar(hi) - lstar(lo))
        assert d >= min_dl, (
            f'{name} ({window} on {text}): rungs {a} and {b} are {lo.name()} and '
            f'{hi.name()}, dL*={d:.2f} -- under {min_dl}, the surfaces merge')

# JAN-471: and the bottom rung has somewhere to be. A relative ladder has nothing
# to be relative to at L* 0 -- off pure black the first step is +4.32 dL*, the
# thinnest first rung in the table -- so the base is floored, the whole ladder
# lifts with it, and this is the pair of facts that makes that a ladder fix and
# not a lift of one surface: the floor is cleared, and no scheme above the floor
# moves by so much as a byte.
for name, window, text in palettes:
    use(window, text)
    base = mod.flat_ladder_base()
    if lstar(QColor(window)) >= min_lstar:
        assert base.name() == QColor(window).name(), (
            f'{name} ({window} on {text}): the window is L* '
            f'{lstar(QColor(window)):.2f}, clear of the L* {min_lstar} floor, and '
            f'the ladder still moved it to {base.name()} -- the floor is for the '
            f'dark end and must leave every other scheme exactly as it was')
        continue
    assert lstar(base) >= min_lstar, (
        f'{name} ({window} on {text}): the ladder\'s base is {base.name()}, L* '
        f'{lstar(base):.2f} -- under the L* {min_lstar} floor after '
        f'{mod.FLAT_LADDER_MAX_LIFT} steps, so the chrome is a black band')
    # ...and the lift is a step *toward* the text, i.e. the direction the rungs
    # go, so the base cannot have climbed past the rung above it.
    assert lstar(base) < lstar(mod.flat_step(base, 1)), (
        f'{name}: the floored base {base.name()} is not below its own first rung')
# A widget with its own palette gets its own base, for the same reason it gets its
# own desk: a dialog handed a black palette on a grey session is still black.
solo_black = QWidget()
p = QPalette()
p.setColor(QPalette.Window, QColor('#000000')); p.setColor(QPalette.WindowText, QColor('#ffffff'))
solo_black.setPalette(p)
use('#efefef', '#000000')
assert lstar(mod.flat_ladder_base(solo_black)) >= min_lstar, (
    f'flat_ladder_base ignored the widget palette: '
    f'{mod.flat_ladder_base(solo_black).name()} on a black widget in a grey session')
assert mod.flat_ladder_base().name() == '#efefef', (
    'flat_ladder_base moved a light application palette')

# JAN-217: and the pair the ladder never carried. A desk is not a rung of the
# panel stack -- it is the surface a document sits on, and its job is to be told
# apart from that document. So it is measured against both: the paper it holds,
# to DESK_MIN_DL, and the window it sits in, to the same floor as any other two
# surfaces that meet. Nothing about this needed a human looking at a picture.
for name, window, text in palettes:
    use(window, text)
    desk = mod.flat_desk_colour()
    d_paper = abs(lstar(desk) - lstar(QColor(paper)))
    assert d_paper >= desk_min_dl, (
        f'{name} ({window} on {text}): the desk is {desk.name()} and the paper on '
        f'it is {paper}, dL*={d_paper:.2f} -- under {desk_min_dl}, so the page has '
        f'no edge')
    d_win = abs(lstar(desk) - lstar(QColor(window)))
    assert d_win >= min_dl, (
        f'{name} ({window} on {text}): the desk is {desk.name()} on a window of '
        f'{window}, dL*={d_win:.2f} -- under {min_dl}, so the stage and the panel '
        f'beside it are one field')

# A document that is not a white page says so, and the desk follows it: the
# direction is read off the paper, not off the palette's polarity, so a black
# letterbox on a dark window gets a desk *lighter* than the window where a white
# page on the same window gets one darker. Both still clear DESK_MIN_DL.
use('#0d0d0d', '#e5e1e7')
page_desk = mod.flat_desk_colour()
box_desk = mod.flat_desk_colour(paper='#000000')
assert lstar(box_desk) > lstar(QColor('#0d0d0d')) > lstar(page_desk), (
    f'a black document should push the desk the other way: page desk '
    f'{page_desk.name()}, letterbox desk {box_desk.name()}')
assert abs(lstar(box_desk) - lstar(QColor('#000000'))) >= desk_min_dl, (
    f'the letterbox desk is {box_desk.name()}, dL* '
    f'{abs(lstar(box_desk) - lstar(QColor("#000000"))):.2f} off black')
box_area = QScrollArea()
mod.flat_desk(box_area, paper='#000000')
assert box_desk.name() in box_area.styleSheet(), (
    f'flat_desk(paper=...) did not reach the sheet: {box_area.styleSheet()!r}')

# Section 3: the ladder is relative and direction-aware. Light session: down.
# Dark session: up. Same code, same call, opposite directions.
for window, text, up in (('#15161c', '#e4e5ec', True), ('#e9eaf4', '#1a1b21', False)):
    use(window, text)
    base = QColor(window)
    one, two = mod.flat_step(base, 1), mod.flat_step(base, 2)
    assert (one.lightness() > base.lightness()) is up, f'step 1 went the wrong way on {window}'
    assert (two.lightness() > one.lightness()) is up, f'step 2 went the wrong way on {window}'
    assert (mod.flat_step(base, -1).lightness() < base.lightness()) is up, 'negative step'
    assert mod.flat_step(base, 0).name() == base.name(), 'step 0 moved'
    # Base spelt out, so this says the two functions agree and nothing about where
    # the ladder starts; where it starts is the floor block above (JAN-471), and
    # the two were worth separating -- #15161c is L* 7.36, a third of a dL* clear
    # of the floor, so a one-assertion version of this would fail on a figure
    # rather than on a disagreement the day the floor is raised.
    assert mod.flat_tone(1, base) == one.name(), 'flat_tone disagrees with flat_step'
assert (mod.FLAT_R_FLUSH, mod.FLAT_R_CARD, mod.FLAT_R_PILL) == (0, 6, 999), 'radius tokens'

# The scroll bars: a line, not a box. Qt only honours a border-radius up to half
# the box and drops it silently above that, so `FLAT_R_PILL` on its own would
# hand the handle square corners -- which is the thing being complained about.
# Checked as a number here and as pixels in the before/after on JAN-205.
assert mod.flat_pill(mod.FLAT_SCROLL_W) == mod.FLAT_SCROLL_W // 2, 'pill radius'
assert mod.flat_pill(2000) == mod.FLAT_R_PILL, 'flat_pill has to stop at the token'

# And the premise behind flat_pill, measured in pixels rather than asserted:
# half the box rounds, the token on its own does not. This is the corner the
# whole of JAN-216 is about -- a white button on a black host, so the top-left
# pixel is the host showing through a rounded corner, or the button if Qt has
# dropped the rounding. If a future Qt starts clamping the way a browser does,
# this is where that turns up, and flat_pill becomes unnecessary rather than
# wrong.
from PySide6.QtWidgets import QPushButton
host = QWidget(); host.resize(40, 40); host.setStyleSheet('background:#000000;')
probe_btn = QPushButton(host); probe_btn.setGeometry(8, 8, 24, 24)


def corner(radius):
    probe_btn.setStyleSheet(f'background:#ffffff;border:none;'
                            f'border-radius:{radius}px;')
    app.processEvents()
    return host.grab().toImage().pixelColor(8, 8).name()


assert corner(mod.flat_pill(24)) == '#000000', (
    f'a pill at half a 24px box left its corner at {corner(mod.flat_pill(24))}, '
    f'not the host colour -- Qt did not round it')
assert corner(mod.FLAT_R_PILL) == '#ffffff', (
    f'Qt clamped border-radius:{mod.FLAT_R_PILL}px after all, so the corner came '
    f'out {corner(mod.FLAT_R_PILL)} -- flat_pill is now unnecessary, not wrong')
use('#0d0d0d', '#e5e1e7')
win = QMainWindow(); win.show(); app.processEvents()
mod.flat_scroll(win)
bars = app.styleSheet()
assert win.styleSheet() == '', 'flat_scroll put its sheet on the window, not the app'
for want in (f'width:{mod.FLAT_SCROLL_W}px', f'height:{mod.FLAT_SCROLL_W}px',
             f'border-radius:{mod.FLAT_SCROLL_REST // 2}px',
             f'padding:0 {mod.FLAT_SCROLL_INSET}px', f'padding:{mod.FLAT_SCROLL_INSET}px 0',
             'QScrollBar:vertical:hover,QScrollBar:horizontal:hover{padding:0;}',
             'QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0;'):
    assert want in bars, f'flat_scroll: no {want} -- {bars}'
assert 'solid' not in bars and 'border:none' in bars, 'flat_scroll drew a box'
assert bars.count('background:transparent') >= 4, 'flat_scroll drew a track'
assert mod.FLAT_SCROLL_REST == 4, (
    f'the resting handle is {mod.FLAT_SCROLL_REST}px, and JAN-351 asked for a 4px '
    f'line in all three code bases')
# and the handle is a step clear of the surface it runs down, on every palette
for name, window, text in palettes:
    use(window, text)
    mod.flat_scroll(win)
    # Against the surface the bar runs down -- the panel body, rung L1 -- and not
    # against the raw window, which stopped being the same colour as that rung on
    # a near-black scheme when the ladder got its floor (JAN-471).
    handle = QColor(mod.flat_tone(3)); body = QColor(mod.flat_tone(0))
    d = abs(lstar(handle) - lstar(body))
    assert d >= min_dl, (f'{name}: the scroll bar handle is {handle.name()} on '
                         f'{body.name()}, dL*={d:.2f} -- under {min_dl}, invisible')

# JAN-351, and in pixels, because "too wide" was a measurement and not a taste:
# a 4px line at rest, the full 8px bar while the pointer is anywhere over it, the
# bar's extent the same in both -- so nothing reflows under the pointer -- and
# the strip either side of the resting line showing whatever is behind the bar
# rather than a track. Measured on a garish host, so a painted track cannot hide
# in a near-match with the scheme.
#
# The hover is sent rather than pointed: `WA_UnderMouse` plus a QHoverEvent is
# what a real pointer over the bar leaves behind, and it is the only form of it
# available to a headless run.
from PySide6.QtWidgets import QFrame, QScrollArea
from PySide6.QtCore import QEvent, QPoint, QPointF
from PySide6.QtGui import QHoverEvent

HOST = '#00ff00'
for name, window, text in (('dark', '#0d0d0d', '#e5e1e7'), ('light', '#e9eaf4', '#1a1b21')):
    use(window, text)
    host = QWidget(); host.setStyleSheet(f'background:{HOST};'); host.resize(220, 160)
    area = QScrollArea(host); area.setGeometry(10, 10, 200, 140)
    area.setFrameShape(QFrame.NoFrame)
    inner = QLabel('x\n' * 200); area.setWidget(inner)
    host.show(); app.processEvents()
    mod.flat_scroll(win)                        # the sheet is the application's
    app.processEvents()
    vbar = area.verticalScrollBar()
    assert vbar.isVisible(), f'{name}: no vertical scroll bar to measure'

    def widest_handle_run():
        img = host.grab().toImage()
        at = vbar.mapTo(host, QPoint(0, 0))
        assert vbar.width() == mod.FLAT_SCROLL_W, (
            f'{name}: the bar is {vbar.width()}px of room, not {mod.FLAT_SCROLL_W} '
            f'-- a hover that changes this reflows the view under the pointer')
        widest, gutter_clean = 0, True
        for y in range(at.y(), at.y() + vbar.height()):
            row = [img.pixelColor(x, y).name()
                   for x in range(at.x(), at.x() + vbar.width())]
            widest = max(widest, sum(1 for c in row if c != HOST))
            if any(c != HOST for c in row[:mod.FLAT_SCROLL_INSET] + row[-mod.FLAT_SCROLL_INSET:]):
                gutter_clean = False
        return widest, gutter_clean

    rest, clean = widest_handle_run()
    assert rest == mod.FLAT_SCROLL_REST, (
        f'{name}: the resting handle measures {rest}px, not {mod.FLAT_SCROLL_REST}')
    assert clean, (f'{name}: something is painted in the {mod.FLAT_SCROLL_INSET}px '
                   f'either side of the resting line -- the track is back')

    vbar.setAttribute(_Qt.WA_UnderMouse, True)
    at = QPointF(vbar.width() / 2, vbar.height() - 4)   # over the bar, not the handle
    app.sendEvent(vbar, QHoverEvent(QEvent.HoverEnter, at, QPointF(-1, -1)))
    app.sendEvent(vbar, QHoverEvent(QEvent.HoverMove, at, QPointF(at.x(), at.y() - 1)))
    app.processEvents()
    hovered, _ = widest_handle_run()
    assert hovered == mod.FLAT_SCROLL_W, (
        f'{name}: the handle came out {hovered}px under the pointer, not the full '
        f'{mod.FLAT_SCROLL_W} -- the bar\'s :hover rule is not reaching the groove')
    vbar.setAttribute(_Qt.WA_UnderMouse, False)
    host.hide(); host.deleteLater(); app.processEvents()

# JAN-218: the menu bar, which is the one piece of chrome a third-party Qt style
# takes off the suite. `darkly` hands the bar QMainWindow builds a per-widget
# palette of its own -- a fixed #1d2027 in *both* schemes -- and a per-widget
# palette beats the application's, so in Light that was a near-black bar across
# the top of a near-white window.
#
# The hostile palette is installed here by hand rather than waited for. The real
# style is exercised too (`live_menubar`, under QT_QPA_PLATFORMTHEME=kde), but
# that run can only bite on a machine that has the style -- under Fusion it
# passes vacuously and the regression walks back in. This half needs no style's
# cooperation: a per-widget palette is Qt, not KDE, so the mechanism is checked
# wherever the guard runs. The two halves are both here for that reason.
# Read off the bar in Jan's own session, role by role, rather than invented: a
# style does not install one wrong colour, it installs a whole palette, and a
# fixture that only moves Window would be satisfied by a fix that only writes
# Window back. The green highlight is the tell -- his accent is lavender.
HOSTILE = {'Window': '#1d2027', 'WindowText': '#c2c6d6', 'Base': '#0e1118',
           'Text': '#e1e2ec', 'Button': '#272a31', 'ButtonText': '#e1e2ec',
           'Highlight': '#b0d281', 'HighlightedText': '#213600'}
use('#f2f2f2', '#1c181e')
mwin = QMainWindow(); mwin.resize(420, 120)
mbar = mwin.menuBar(); mmenu = mbar.addMenu('&File'); mmenu.addAction('Open')
hostile = QPalette()
for grp in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
    for role, col in HOSTILE.items():
        hostile.setColor(grp, getattr(QPalette, role), QColor(col))
mbar.setPalette(hostile)
mwin.show(); app.processEvents()


def bar_paint():
    """The far right of the bar, where no menu title reaches."""
    app.processEvents()
    r = mbar.geometry()
    return mwin.grab().toImage().pixelColor(r.x() + r.width() - 3,
                                            r.y() + r.height() // 2).name()


assert mbar.palette().color(QPalette.Window).name() == HOSTILE['Window'], (
    'the fixture is not hostile: a per-widget palette no longer beats the '
    'application one, so this check has stopped checking anything')
assert bar_paint() == HOSTILE['Window'], (
    f'the hostile bar paints {bar_paint()} and not the {HOSTILE["Window"]} it '
    f'was given -- the fixture does not reach the pixels')
mod.flat_menubar(mbar)
# Both halves of the fix, and the second one is why the palette alone is not it:
# `darkly` does not read the palette for this bar's background at all, and went
# on painting #1d2027 with a corrected palette under it (measured on JAN-218).
# So the fill is stated *and* the palette is handed back -- and then it all has to
# survive a live scheme change, which is the trap the frozen stylesheets were.
for window, text in (('#f2f2f2', '#1c181e'), ('#0d0d0d', '#e5e1e7'),
                     ('#f2f2f2', '#1c181e')):
    use(window, text)
    app.processEvents()                 # ApplicationPaletteChange is posted, not sent
    got = mbar.palette().color(QPalette.Window).name()
    assert got == window, (
        f'the menu bar palette is {got} on a window of {window} -- a scheme the '
        f'bar did not follow (dL*={abs(lstar(QColor(got)) - lstar(QColor(window))):.2f})')
    # The chrome-bar rung, which is the ruler and the toolbars beside it and
    # since JAN-743 this bar too -- Jan asked for the menu bar in *"same grey as
    # the highlighted ruler"*, so the assertion is `flat_bar_tone()` and not a
    # second spelling of it. It was the L1 rung until then. What this is for is
    # unchanged: `darkly`'s frozen #1d2027 is neither.
    assert bar_paint() == mod.flat_bar_tone(), (
        f'the menu bar paints {bar_paint()} on a window of {window}, and the '
        f'chrome-bar rung it is supposed to be on is {mod.flat_bar_tone()}')
    # The roles that decide what a menu bar and its drop-downs look like: the
    # fill, the titles on it, and the accent behind an open menu. Base, Text,
    # Button and ButtonText are deliberately not here -- Qt's stylesheet
    # machinery writes those from the sheet's own `background` and `color`, which
    # is it doing its job rather than the bar keeping something stale, and in the
    # dark arm it leaves the bar a *better* Text than the application has.
    for role in ('WindowText', 'Highlight', 'HighlightedText'):
        r = getattr(QPalette, role)
        assert mbar.palette().color(r).name() == app.palette().color(r).name(), (
            f'the menu bar kept a stale {role}: {mbar.palette().color(r).name()} '
            f'against the application\'s {app.palette().color(r).name()}')
    # ...and the drop-downs, which inherit the bar's palette the moment it has
    # one of its own. Before JAN-218 they were the one part of the menu that was
    # right, because a bar palette the *style* installs is not inherited and an
    # explicitly set one is -- so handing the bar a palette back could have
    # broken them, and this is the assertion that says it did not.
    #
    # Window, Base and Text are not asked of the drop-down any more, and that is
    # JAN-743 rather than a relaxation: the kit now *states* the menu's fill, so
    # Qt writes the sheet's own `background` and `color` back into the menu's
    # palette exactly as it already does for the bar -- which is why those four
    # roles are absent from the bar's list two blocks up, for the same reason.
    # That the menu's fill equals the bar's is the whole point -- Jan asked for
    # the bar in the colour of its pulldowns -- so it is asserted below, where it
    # says what it means instead of being a role that happened to match.
    for role in ('WindowText', 'Highlight', 'HighlightedText'):
        r = getattr(QPalette, role)
        assert mmenu.palette().color(r).name() == app.palette().color(r).name(), (
            f'the drop-down inherited a stale {role} off the bar: '
            f'{mmenu.palette().color(r).name()} against the application\'s '
            f'{app.palette().color(r).name()}')
    # The bar and its pulldowns are one surface (JAN-743). Measured off the two
    # palettes rather than off the sheet text, so a rule that is written and then
    # beaten by the style still fails here.
    menu_bg = mmenu.palette().color(QPalette.Window).name()
    assert menu_bg == mod.flat_bar_tone(), (
        f'the drop-down is {menu_bg} and the bar above it is {mod.flat_bar_tone()}'
        f' -- Jan asked for one colour for both (JAN-743)')
assert 'solid' not in mbar.styleSheet(), 'flat_menubar drew a line under the bar'
assert 'palette(' not in mbar.styleSheet(), (
    'flat_menubar left a palette() reference in the bar\'s own sheet, which '
    'resolves against the palette the style put on the bar -- the fault itself')
# The bar is structurally deaf: ApplicationPaletteChange only reaches top-level
# widgets, and the PaletteChange the rest get is sent because their resolved
# palette moved -- which an explicitly set one does not. So the restyle is heard
# on the window as well, and that is one filter object on two hosts.
mod.flat_menubar(mbar)
assert len([c for c in mbar.children() if isinstance(c, type(mbar._flat_restyler))]) == 1, (
    'flat_menubar stacked a second restyler')

# --- the checked plate (JAN-889) ---------------------------------------------
#
# Driven off the two scheme fixtures through both arms of the Appearance control,
# and not off REFERENCE_PALETTES, because this is the one rule in the kit whose
# input is `Highlight` -- a (window, text) pair cannot state the fault, and the
# mirrored arm's highlight is not the published one (`theme_mirror_accent` puts
# it back on `inversePrimary`). The four rows are the whole input space Jan has:
# his own scheme in both modes, and a genuinely light scheme in both.
#
# **A contrast ratio cannot see this fault and nor can a share threshold.** The
# broken light arm measured 7.68:1 in PAGEdesigner and passed; "plate at full
# saturation" is 60.7% of the control on the *working* dark arm. What separates
# fault from fix on both polarities, with no number to tune, is which of the two
# marks is the dark one -- asserted on real pixels by
# `tools/check-checked-plate.py`. This half is the arithmetic underneath it.
FIXTURES = (('scheme-dark.json', 'his own scheme'),
            ('scheme-light.json', 'a genuinely light scheme'))
ARMS = ('as published', 'mirrored')
tinted = 0
for fixture, what in FIXTURES:
    scheme = mod.theme_read_scheme(os.path.join(sys.argv[3], 'tools', 'fixtures', fixture))
    assert scheme is not None, f'{fixture} does not read as a scheme'
    published = mod.theme_palette_from_scheme(scheme)
    assert published is not None, f'{fixture} carries no window colour'
    for arm in ARMS:
        pal = (published if arm == 'as published'
               else mod.theme_mirror_palette(published, scheme))
        app.setPalette(pal)
        where = f'{fixture} {arm} ({what})'
        highlight = pal.color(QPalette.Highlight)
        base = mod.flat_ladder_base()
        bar = mod.flat_step(base, mod.FLAT_BAR_LEVEL - 1,
                            pal.color(QPalette.WindowText))
        plate = mod.flat_plate_colour()
        drop = mod.flat_lstar(bar) - mod.flat_lstar(plate)
        raw_drop = mod.flat_lstar(bar) - mod.flat_lstar(highlight)

        # The rule itself, on every arm: a plate is a lift of the bar it is cut
        # into and never a hole through it.
        assert drop <= mod.FLAT_PLATE_MAX_DROP, (
            f'{where}: the checked plate {plate.name()} sits {drop:.2f} L* below '
            f'the bar {bar.name()}, past FLAT_PLATE_MAX_DROP of '
            f'{mod.FLAT_PLATE_MAX_DROP} -- that is a hole in the bar, and at a '
            f'16px glyph a hole reads as a solid block (JAN-889)')

        if raw_drop <= mod.FLAT_PLATE_MAX_DROP:
            # Byte for byte, and this is the half that proves no dark scheme
            # moved. Not "close enough": the same QColor, so a scheme that was
            # right before this rule existed is untouched by it.
            assert plate.name() == highlight.name(), (
                f'{where}: the scheme\'s own Highlight {highlight.name()} clears '
                f'the floor at {raw_drop:+.2f} L* off the bar and was replaced '
                f'anyway, with {plate.name()}')
        else:
            tinted += 1
            # The arm really is past the floor with the raw role, so the branch
            # above is being exercised rather than being dead code.
            assert plate.name() != highlight.name(), (
                f'{where}: the raw Highlight is {raw_drop:.2f} L* below the bar '
                f'and went in unchanged')
            # What replaced it is a rung toward that same highlight -- not a
            # colour this kit invented, and not the accent itself.
            steps = next((n for n in range(1, mod.FLAT_PLATE_MAX_STEPS + 1)
                          if mod.flat_step(base, n, highlight).name() == plate.name()),
                         None)
            assert steps is not None, (
                f'{where}: the plate {plate.name()} is not any rung from the '
                f'ladder base {base.name()} toward {highlight.name()} inside '
                f'{mod.FLAT_PLATE_MAX_STEPS} steps -- a tint of the accent is '
                f'the one thing it is allowed to be')
            # And it reads as checked at all: a plate inside FLAT_DESK_MIN_DL of
            # the bar or of the window is a control with nothing on it. This is
            # the floor FLAT_PLATE_MAX_DROP is the ceiling of.
            for surface, name in ((bar, 'the bar it is cut into'),
                                  (base, 'the window behind it')):
                assert mod.flat_dl(plate, surface) >= mod.FLAT_DESK_MIN_DL, (
                    f'{where}: the plate {plate.name()} is only '
                    f'{mod.flat_dl(plate, surface):.2f} L* off {name} '
                    f'({surface.name()}), under FLAT_DESK_MIN_DL of '
                    f'{mod.FLAT_DESK_MIN_DL} -- it does not read as checked')

        # The glyph on it reads, whichever ink won.
        glyph = mod.flat_plate_ink(plate)
        assert mod.flat_contrast(plate, glyph) >= mod.FLAT_INK_MIN_CONTRAST, (
            f'{where}: the glyph {glyph.name()} on the plate {plate.name()} is '
            f'{mod.flat_contrast(plate, glyph):.2f}:1, under '
            f'{mod.FLAT_INK_MIN_CONTRAST}:1')
        # ...and the bar actually wears what this measured it against, so the
        # whole block is not arithmetic against a surface nothing paints.
        assert mod.flat_bar_tone() == bar.name(), (
            f'{where}: the chrome bar paints {mod.flat_bar_tone()} and the plate '
            f'was measured against {bar.name()}')

# A rule that never fires on any scheme the suite can be handed is a rule nobody
# is testing. Two of the four arms are the fault; the other two must not be.
assert tinted == 2, (
    f'{tinted} of 4 fixture arms needed a tinted plate, expected 2 -- the light '
    f'fixture as published and the dark fixture mirrored, which is Jan\'s own '
    f'light mode. A 0 here means the guard has stopped exercising the fix')
'''
    r = subprocess.run([sys.executable, "-c", probe,
                        str(ROOT / "apps" / app / f"{app}.py"), TABLE, str(ROOT)],
                       capture_output=True, text=True, timeout=300)
    if r.returncode == 0:
        return []
    last = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
    return [f"{app}: the kit does not work when run -- {last[-1] if last else 'no output'}"]


#: Where each glass app's document is, in its main window's coordinates: the part
#: that must stay solid in glass mode. An expression over `w`, the main window.
GLASS_DOCUMENT = {
    "webcreator": "QRect(w.view.viewport().mapTo(w, w.view.mapFromScene(w.view.page_rect())"
                  ".boundingRect().topLeft()), w.view.mapFromScene(w.view.page_rect())"
                  ".boundingRect().size()).intersected(QRect(w.view.viewport().mapTo(w, QPoint(0, 0)),"
                  " w.view.viewport().size()))",
    "digitalartist": "(lambda r: QRect(w.canvas.mapTo(w, r.topLeft()), r.size()))"
                     "(QRectF(w.canvas._img_rect()).toRect().adjusted(1, 1, -1, -1))",
    # the whole viewport: the picture and its #303030 desk both stay solid (JAN-757)
    "paint": "(lambda v: QRect(v.mapTo(w, QPoint(0, 0)), v.size()))(w.canvas.parentWidget())",
    "movie": "(lambda v: QRect(v.mapTo(w, QPoint(0, 0)), v.size()))"
             "(w.video if w.video.isVisible() else w.still)",
}


def live_glass(app: str) -> list[str]:
    """Glass, for real, on the app's own main window (offscreen, in a subprocess).

    The flat rules still hold in solid mode and glass leaves nothing behind when
    it goes; in glass mode the chrome is see-through, the document is solid, no
    line is drawn under the horizontal icon bar, menus stay solid, and text
    clears 4.5 to 1 on every layer over the worst backdrop there is.
    """
    import subprocess
    probe = r'''
import importlib.util, json, os, sys, tempfile
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ.pop('JUSTA_GLASS', None)
home = tempfile.mkdtemp(prefix='glass-live-')
os.environ['HOME'] = home
os.environ['XDG_CONFIG_HOME'] = os.path.join(home, 'config')
os.environ.pop('HYPRLAND_INSTANCE_SIGNATURE', None)
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QMenu, QToolBar, QDialog, QLineEdit, QWidget
src, name, doc = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.dirname(src))
spec = importlib.util.spec_from_file_location('appmod', src)
m = importlib.util.module_from_spec(spec); sys.modules['appmod'] = m
spec.loader.exec_module(m)
app = QApplication(['check-flat-glass'])
m.theme_follow_desktop(app)
m.glass_prepare(name)
bad = []
def fail(what): bad.append(what)

# the judges, on the answers the desktops give
ok = '{"option":"decoration:blur:enabled","bool":true}'
if m.glass_judge(ok, '{"no_blur": false}', '{"opaque": false}') != (True, 'the desktop frosts this window'):
    fail('judge: a clear Hyprland yes was not frosted')
for args in (('{"bool": false}', '{"no_blur": false}', '{"opaque": false}'),
             (ok, '{"no_blur": true}', '{"opaque": false}'),
             (ok, '{"no_blur": false}', '{"opaque": true}'),
             ('garbage', '{"no_blur": false}', '{"opaque": false}')):
    if m.glass_judge(*args)[0]:
        fail(f'judge: {args} was frosted')
if m.glass_judge_windows(19045, True)[0] or m.glass_judge_windows(22621, False)[0] \
        or m.glass_judge_windows(22621, None)[0] or not m.glass_judge_windows(22621, True)[0] \
        or m.glass_judge_windows(26100, True, True, 0, -2147024809)[0]:
    fail('judge: Windows answers judged wrongly')
# the pop-ups' judge (JAN-1157): frosted only on a clear yes and a floor
if m.glass_judge_popups('{"bool": true}', '{"float": 0.6}') != (True, 0.6) \
        or m.glass_judge_popups('{"int": 1}', '{"float": 0.5}') != (True, 0.5):
    fail('judge: pop-ups frosted with a floor were not judged frosted')
for args in (('{"bool": false}', '{"float": 0.6}'), ('{"bool": true}', 'garbage'),
             (None, None), ('garbage', '{"float": 0.6}'), ('{"bool": true}', None)):
    if m.glass_judge_popups(*args) != (False, 1.0):
        fail(f'judge: pop-ups {args} were not solid with a floor of 1')

# what the desktop said is kept for the next start, and a solid answer wins
m.glass_remember(frosted=True, popups=True, floor=0.6, finish=(1.0, 1.0, 0.2),
                 backdrop=[(1.5, 2.0, 3.0), (0, 0, 0)])
said = m.glass_desktop_said()
if said != {'frosted': True, 'popups': True, 'floor': 0.6, 'finish': (1.0, 1.0, 0.2),
            'backdrop': [(1.5, 2.0, 3.0), (0.0, 0.0, 0.0)]}:
    fail(f'settings: the desktop\'s answer came back as {said}')
m.glass_remember(frosted=False, popups=False, floor=1.0)
if m.glass_desktop_said().get('frosted') is not False:
    fail('settings: a solid answer did not replace a frosted one')
if m.glass_desktop_said('no-such-app') != {}:
    fail('settings: an app never asked about has an answer')
if m.glass_wanted():
    fail('settings: keeping the desktop\'s answer switched glass on')

# off by default, and the switch is where the modes are
if m.glass_wanted():
    fail('glass is on with no setting')
menu = m.theme_menu()
if 'Glass' not in [a.text() for a in menu.actions()]:
    fail('no Glass switch beside Light / Dark / Follow desktop')
elif next(a for a in menu.actions() if a.text() == 'Glass').isEnabled():
    fail('the Glass switch is enabled on a platform that cannot frost')

MW = getattr(m, 'MainWindow', None) or m.Main
if hasattr(MW, 'after_show'):
    MW.after_show = lambda self: None
w = m.glass_install(MW())
w.resize(1600, 1000); w.show()
m.flat_scroll(w)
for _ in range(40): app.processEvents()
if w.testAttribute(Qt.WA_TranslucentBackground):
    fail('solid mode: the window was made see-through with glass off')

def sheets():
    # keyed on the widgets themselves, held, so no key can be a recycled id
    return {x: x.styleSheet() for x in app.allWidgets()}

def render():
    img = QImage(QWidget.size(w), QImage.Format_ARGB32_Premultiplied); img.fill(0)
    w.render(img, QPoint(0, 0))
    return img

def alpha(img, x, y):
    return QColor.fromRgba(img.pixel(x, y)).alpha()

m.glass_save(True)
for theme in ('dark', 'light'):
    app._justa_theme.set_mode(theme)
    for _ in range(10): app.processEvents()
    solid = sheets()
    from PySide6.QtWidgets import QTabBar
    def docks():
        return ([(d.objectName(), d.isVisible(), d.size().toTuple())
                 for d in w.findChildren(m._FQDock)],
                sorted(t.count() for t in w.findChildren(QTabBar) if t.isVisible()))
    before = docks()
    m.glass_assume_frosted_for_tests(w)
    for _ in range(10): app.processEvents()
    if not m.glass_painting():
        fail(f'{theme}: glass did not go on when the window was frosted')
        break
    img = render()
    # a broader sheet on a QMainWindow has hidden tabbed panels before (see
    # WEBcreator's style_separators): every panel is where it was, the same size
    now = docks()
    if now[1] != before[1] or [d[:2] for d in now[0]] != [d[:2] for d in before[0]] \
            or any(abs(a - b) > 2 for d, e in zip(now[0], before[0]) if d[1]
                   for a, b in zip(d[2], e[2])):
        gone = [(d, e[2]) for d, e in zip(docks()[0], before[0]) if d != e][:4]
        fail(f'{theme}: glass moved, hid or resized panels: {gone or "tab groups changed"}')
    # the chrome is glass
    bars = [('menu bar', w.menuBar())] + [(f'toolbar {t.windowTitle()!r}', t)
            for t in w.findChildren(QToolBar) if t.isVisible() and t.parent() is w]
    if w.statusBar().isVisible():
        bars.append(('status bar', w.statusBar()))
    for label, bar in bars:
        r = QRect(bar.mapTo(w, QPoint(0, 0)), bar.size())
        empty = [QPoint(x, r.center().y()) for x in range(r.left() + 2, r.right() - 2, 7)
                 if bar.childAt(bar.mapFrom(w, QPoint(x, r.center().y()))) is None]
        if empty and min(alpha(img, p.x(), p.y()) for p in empty) == 255:
            fail(f'{theme}: the {label} is solid on glass')
    for d in w.findChildren(m._FQDock):
        if d.isVisible() and not d.isFloating() and 'border-radius:%dpx' % m.FLAT_GLASS_CARD_R not in d.styleSheet():
            fail(f'{theme}: panel {d.windowTitle()!r} is not a glass card')
    # the document is solid
    rect = eval(doc, {'w': w, 'QRect': QRect, 'QPoint': QPoint, 'QRectF': QRectF, 'QSize': QSize})
    if rect.isEmpty():
        fail(f'{theme}: the document has no area to measure')
    else:
        pts = [(x, y) for x in range(rect.left() + 1, rect.right() - 1, max(1, rect.width() // 12))
               for y in range(rect.top() + 1, rect.bottom() - 1, max(1, rect.height() // 12))]
        thin = [(x, y) for x, y in pts if alpha(img, x, y) != 255]
        if thin:
            fail(f'{theme}: the document is see-through at {len(thin)} of {len(pts)} points, e.g. {thin[0]}')
    # no line under the horizontal icon bar: the last row of every top toolbar
    # is the sheet, the same as the middle of the bar, wherever it is empty
    for t in w.findChildren(QToolBar):
        if not t.isVisible() or t.parent() is not w or w.toolBarArea(t) != Qt.TopToolBarArea:
            continue
        r = QRect(t.mapTo(w, QPoint(0, 0)), t.size())
        for x in range(r.left() + 4, r.right() - 4, 11):
            if t.childAt(t.mapFrom(w, QPoint(x, r.bottom()))) is not None \
                    or t.childAt(t.mapFrom(w, QPoint(x, r.center().y()))) is not None:
                continue
            if img.pixel(x, r.bottom()) != img.pixel(x, r.center().y()):
                fail(f'{theme}: a line under the icon bar {t.windowTitle()!r} at x={x}')
                break
    # menus and dialogs stay solid
    pop = QMenu(w); pop.addAction('A solid menu'); pop.resize(200, 60)
    pimg = QImage(pop.size(), QImage.Format_ARGB32_Premultiplied); pimg.fill(0)
    pop.render(pimg, QPoint(0, 0))
    if alpha(pimg, 100, 30) != 255:
        fail(f'{theme}: a menu is see-through')
    dlg = QDialog(w); edit = QLineEdit(dlg)
    if m.flat_glass(edit, 'field') is not None:
        fail(f'{theme}: a dialog is treated as glass')
    # pop-ups wear glass only while the desktop frosts them too (JAN-1157), are
    # see-through from before their windows exist, and their text is readable
    from PySide6.QtWidgets import QComboBox
    host = w.centralWidget() or w
    made = []
    def pops():
        # made afresh each time, as a pop-up is made after the window is built
        for x in made:
            x.deleteLater()
        made.clear()
        right = QMenu(w); right.addAction('A right-click menu')
        bar_menu = w.menuBar().addMenu('Glass test'); bar_menu.addAction('A pulldown item')
        combo = QComboBox(host); combo.addItems(['one', 'two'])
        made.extend([right, combo])
        made.append(bar_menu.menuAction())
        out = [('a right-click menu', right, QPoint(100, 30)),
               ('a menu bar pulldown', bar_menu, QPoint(100, 30)),
               ('a combo list', combo.view().parentWidget(), QPoint(100, 30))]
        return out
    def through(x, at):
        x.ensurePolished(); x.resize(200, 60)
        im = QImage(x.size(), QImage.Format_ARGB32_Premultiplied); im.fill(0)
        x.render(im, QPoint(0, 0))
        return alpha(im, at.x(), at.y())
    for label, x, at in pops():
        if through(x, at) != 255:
            fail(f'{theme}: {label} is see-through while the desktop does not frost pop-ups')
    m.glass_assume_frosted_for_tests(w, popups=True, floor=0.6)
    for _ in range(10): app.processEvents()
    g = m.glass_layers()
    want = int(g['popup'][5:-1].split(',')[3])
    if want < round(0.61 * 255):
        fail(f'{theme}: the pop-ups\' fill ({want}/255) is not above the desktop\'s floor')
    for label, x, at in pops():
        if x.testAttribute(Qt.WA_WState_Created) or not (x.ensurePolished() or x.testAttribute(Qt.WA_TranslucentBackground)):
            fail(f'{theme}: {label} was not made see-through before its window existed')
        a = through(x, at)
        if abs(a - want) > 2:
            fail(f'{theme}: {label} is at {a}/255 on glass pop-ups, not the fill\'s {want}')
    from PySide6.QtWidgets import QToolTip
    QToolTip.showText(w.mapToGlobal(QPoint(300, 300)), 'A tooltip on glass', host)
    for _ in range(5): app.processEvents()
    tips = [x for x in app.topLevelWidgets()
            if x.metaObject().className() == 'QTipLabel' and x.isVisible()]
    if not tips:
        fail(f'{theme}: no tooltip to measure')
    else:
        tip = tips[0]
        im = QImage(tip.size(), QImage.Format_ARGB32_Premultiplied); im.fill(0)
        tip.render(im, QPoint(0, 0))
        low = min(alpha(im, x, y) for x in range(0, tip.width(), 3) for y in range(0, tip.height(), 2))
        if not tip.testAttribute(Qt.WA_TranslucentBackground) or abs(low - want) > 2:
            fail(f'{theme}: a tooltip is at {low}/255 on glass pop-ups, not the fill\'s {want}')
    QToolTip.hideText()
    (sr, sa) = g['_sheet']
    pa = want / 255.0
    ptext = m._glass_rgb(g['popup-text'])
    for behind in ((255, 255, 255), (0, 0, 0)):
        if m.glass_contrast(ptext, m.glass_over(sr, pa, behind)) < 4.5:
            fail(f'{theme}: pop-up text under 4.5 to 1 over {behind}')
    m.glass_assume_frosted_for_tests(w, popups=False, floor=1.0)
    for _ in range(10): app.processEvents()
    for label, x, at in pops():
        if through(x, at) != 255:
            fail(f'{theme}: {label} stayed see-through once the desktop stopped frosting pop-ups')
    for x in made:
        if hasattr(x, 'menu'):
            w.menuBar().removeAction(x)
        else:
            x.deleteLater()
    # readable: every text colour over every layer, over white and black
    g = m.glass_layers()
    (sr, sa) = g['_sheet']
    t = m.GLASS_TOKENS[theme]
    if sa + 1e-9 < t['sheet'][1]:
        fail(f'{theme}: the sheet is less solid than Jan chose')
    text = m._glass_rgb(m.glass_text(theme)[0])
    lay = {k: (m._glass_rgb(v[0]), v[1]) for k, v in t.items() if v[0]}
    for behind in ((255, 255, 255), (0, 0, 0)):
        base = m.glass_over(sr, sa, behind)
        for stack in ([], [lay['panel']], [lay['panel'], lay['tab']],
                      [lay['panel'], lay['tab-selected']], [lay['panel'], lay['field']]):
            under = base
            for c, a in stack:
                under = m.glass_over(c, a, under)
            if m.glass_contrast(text, under) < 4.5:
                fail(f'{theme}: text under 4.5 to 1 over {behind} on {len(stack)} layer(s)')
    m.glass_set(False)
    for _ in range(10): app.processEvents()
    if m.glass_painting():
        fail(f'{theme}: glass did not go off when switched off')
    after = sheets()
    drift = [k for k in solid if k in after and solid[k] != after[k]]
    if drift:
        who = drift[0]
        fail(f'{theme}: glass left {len(drift)} widget sheet(s) changed after it went off, e.g. {type(who).__name__} {who.objectName()!r}: {solid[drift[0]][:80]!r} -> {after[drift[0]][:80]!r}')
    m.glass_save(True)              # back on for the next theme's round
print(json.dumps(bad))
'''
    src = ROOT / "apps" / app / f"{app}.py"
    doc = GLASS_DOCUMENT.get(app)
    if doc is None:
        return [f"{app}: GLASS_DOCUMENT does not say where its document is"]
    r = subprocess.run([sys.executable, "-c", probe, str(src), app, doc],
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout).strip().splitlines()[-3:]
        return [f"{app}: glass --live probe failed: {' | '.join(tail)}"]
    try:
        return [f"{app}: {x}" for x in json.loads(r.stdout.strip().splitlines()[-1])]
    except (ValueError, IndexError):
        return [f"{app}: glass --live probe said nothing readable"]


def live_glass_first_frame(app: str) -> list[str]:
    """Glass from the first frame (JAN-1157), on the app's own main window.

    With the desktop's last answer kept as "frosted", the window is wearing
    glass -- pop-ups too -- by the end of its constructor, before it is shown;
    the desktop is still asked, and when it agrees nothing is restyled after the
    window is shown. When it then says solid, the window goes solid and that
    answer is kept for the next start.
    """
    import subprocess
    probe = r'''
import importlib.util, json, os, sys, tempfile
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ.pop('JUSTA_GLASS', None)
home = tempfile.mkdtemp(prefix='glass-first-')
os.environ['HOME'] = home
os.environ['XDG_CONFIG_HOME'] = os.path.join(home, 'config')
os.environ.pop('HYPRLAND_INSTANCE_SIGNATURE', None)
from PySide6.QtWidgets import QApplication
src, name = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.dirname(src))
spec = importlib.util.spec_from_file_location('appmod', src)
m = importlib.util.module_from_spec(spec); sys.modules['appmod'] = m
spec.loader.exec_module(m)
app = QApplication(['check-flat-glass-first'])
m.theme_follow_desktop(app)
m.glass_prepare(name)
bad = []
def fail(what): bad.append(what)
m._GLASS['assume_desktop'] = True           # offscreen, a desktop that frosts
m.glass_save(True)
m.glass_remember(frosted=True, popups=True, floor=0.6, finish=(1.0, 1.0, 0.2))
asked = []
def agrees(self):
    asked.append(True)
    self._settle(True, 'the desktop frosts this window', (self._round, (1.0, 1.0, 0.2), True, 0.6))
say = [agrees]                              # what the desktop answers next
m._GlassFrost._begin = lambda self: say[0](self)
restyles = []
repolish = m.theme_repolish
def counted():
    restyles.append(True)
    repolish()
m.theme_repolish = counted
MW = getattr(m, 'MainWindow', None) or m.Main
if hasattr(MW, 'after_show'):
    MW.after_show = lambda self: None
w = MW()
if not m.glass_painting():
    fail(f'the window was not wearing glass when its constructor finished ({m._GLASS["why"]})')
elif not m._FLAT_GLASS['popups']:
    fail('the pop-ups were not wearing glass when the constructor finished')
elif m.glass_layers()['popup'] not in w.menuBar().styleSheet():
    fail('the menu bar\'s pulldowns were built solid and not glass')
if w.internalWinId():
    fail('the native window existed before the window was shown')
built = len(restyles)
w.resize(1400, 900); w.show()
for _ in range(40): app.processEvents()
if not asked:
    fail('the desktop was not asked once the window was shown')
if len(restyles) != built:
    fail(f'restyled {len(restyles) - built} time(s) after the window was shown, with the desktop agreeing')
if not (w.centralWidget() is None or w.centralWidget().property('glassChrome')):
    fail('the central widget was not marked for the window\'s glass rules')
def disagrees(self):
    self._settle(False, 'the desktop does not frost this window', (self._round, None, False, 1.0))
say[0] = disagrees
m._GLASS['watch'].check()
for _ in range(10): app.processEvents()
if m.glass_painting() or m._FLAT_GLASS['popups']:
    fail('a solid answer from the desktop did not take the window solid')
if m.glass_desktop_said().get('frosted') is not False:
    fail('the solid answer was not kept for the next start')
print(json.dumps(bad))
'''
    src = ROOT / "apps" / app / f"{app}.py"
    r = subprocess.run([sys.executable, "-c", probe, str(src), app],
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout).strip().splitlines()[-3:]
        return [f"{app}: glass first-frame probe failed: {' | '.join(tail)}"]
    try:
        return [f"{app}: {x}" for x in json.loads(r.stdout.strip().splitlines()[-1])]
    except (ValueError, IndexError):
        return [f"{app}: glass first-frame probe said nothing readable"]


def live_menubar(app: str) -> tuple[list[str], str]:
    """The menu bar, under the style that actually takes it off us (JAN-218).

    `live()` reproduces the hostile per-widget palette by hand, which is the half
    that works everywhere. This is the other half: `QT_QPA_PLATFORMTHEME=kde`, so
    Jan's `darkly` is loaded and does to the bar whatever it does to the bar --
    including whatever it starts doing in a future version, which no fixture of
    ours can anticipate. Reproducing the fault at all needs this: under Fusion the
    bar follows the application palette correctly, which is why every offscreen
    render the suite has ever shot came out clean while his own window did not.

    Returns (faults, note). The note says which style the run got and whether that
    style was hostile, because a guard that cannot say "I had nothing to push
    against here" is a guard that reports a vacuous pass as a pass -- and on a
    build machine with no KDE that is exactly what this run is. It is a note and
    not a fault for the same reason: the look is not broken on a machine that does
    not have the style, and `live()` has already checked the mechanism.
    """
    import os
    import subprocess
    probe = r'''
import importlib.util, os, sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtGui import QColor, QPalette
app = QApplication(['check-flat'])
spec = importlib.util.spec_from_file_location('appmod', sys.argv[1])
mod = importlib.util.module_from_spec(spec); sys.modules['appmod'] = mod
spec.loader.exec_module(mod)

#: The two arms of Jan's Appearance control, as the theme kit resolves them -- the
#: pair the fault was measured on, Light first because Light is where it shouted.
ARMS = (('light', '#f2f2f2', '#1c181e'), ('dark', '#0d0d0d', '#e5e1e7'))


def use(window, text):
    p = QPalette()
    for grp in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        p.setColor(grp, QPalette.Window, QColor(window))
        p.setColor(grp, QPalette.WindowText, QColor(text))
    app.setPalette(p)


use(*ARMS[0][1:])
win = QMainWindow(); win.resize(420, 120)
bar = win.menuBar(); bar.addMenu('&File').addAction('Open')
win.show(); app.processEvents()
# Was the style hostile at all? If the bar it was handed already follows the
# application palette, there is nothing here to beat and the run is vacuous.
hostile = bar.palette().color(QPalette.Window).name() != app.palette().color(QPalette.Window).name()
mod.flat_menubar(bar)
for arm, window, text in ARMS + ARMS[:1]:       # and back, so a change is a change
    use(window, text)
    app.processEvents()
    got = bar.palette().color(QPalette.Window).name()
    assert got == window, (
        f'{arm}: the menu bar palette is {got} on a window of {window}')
    r = bar.geometry()
    px = win.grab().toImage().pixelColor(r.x() + r.width() - 3,
                                         r.y() + r.height() // 2).name()
    assert px == mod.flat_bar_tone(), (
        f'{arm}: the menu bar paints {px} on a window of {window}, and the '
        f'chrome-bar rung it is supposed to be on is {mod.flat_bar_tone()} -- a '
        f'fill the style is still painting itself reads #1d2027 here (JAN-218)')
    ink = bar.palette().color(QPalette.WindowText).name()
    assert ink == text, (
        f'{arm}: the menu bar text is {ink} and the scheme says {text}')
print(f'{app.style().objectName()} {"hostile" if hostile else "tame"}')
'''
    env = dict(os.environ, QT_QPA_PLATFORMTHEME="kde", QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", probe,
                        str(ROOT / "apps" / app / f"{app}.py")],
                       capture_output=True, text=True, timeout=300, env=env)
    if r.returncode != 0:
        last = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
        return ([f"{app}: the menu bar does not follow the scheme under "
                 f"QT_QPA_PLATFORMTHEME=kde -- {last[-1] if last else 'no output'}"], "")
    style, _, verdict = r.stdout.strip().partition(" ")
    return [], f"{app}: {style}, {verdict}"


def ladder() -> int:
    """Print the ladder as it measures out on every REFERENCE_PALETTES entry.

    `--live` asserts the rungs are clear of each other and the desk clear of the
    paper; this is the same numbers with the workings shown, for when a palette
    argument needs settling rather than policing -- which is how the mocha
    pure-black case got answered on JAN-208 and the near-white one on JAN-217.
    """
    import subprocess
    probe = r'''
import importlib.util, json, os, sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
app = QApplication(['check-flat'])
spec = importlib.util.spec_from_file_location('appmod', sys.argv[1])
mod = importlib.util.module_from_spec(spec); sys.modules['appmod'] = mod
spec.loader.exec_module(mod)
palettes, rungs, min_dl, desk_min_dl, paper, min_lstar = json.loads(sys.argv[2])

def lstar(c):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    y = 0.2126 * lin(c.red()) + 0.7152 * lin(c.green()) + 0.0722 * lin(c.blue())
    return 116 * (y ** (1 / 3)) - 16 if y > 0.008856 else 903.3 * y

NAMES = {0: 'L1 panel+rows', 1: 'L2 header/card', 2: 'L3 field/selected'}
for name, window, text in palettes:
    p = QPalette()
    for grp in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        p.setColor(grp, QPalette.Window, QColor(window))
        p.setColor(grp, QPalette.WindowText, QColor(text))
    app.setPalette(p)
    print(f'\n{name}  window={window} text={text}')
    # The desk first, and on its own terms. It is not step(-1) any more and it is
    # not a rung of the panel stack: it is worked out from the document, so it is
    # measured against the document and against the window it sits in, and not
    # against the rung above it. The pair nothing used to measure (JAN-217).
    desk = mod.flat_desk_colour()
    d_paper = abs(lstar(desk) - lstar(QColor(paper)))
    d_win = abs(lstar(desk) - lstar(QColor(window)))
    note = ''
    if d_paper < desk_min_dl:
        note += f'  <-- paper under dL* {desk_min_dl}, the page has no edge'
    if d_win < min_dl:
        note += f'  <-- window under dL* {min_dl}, desk and panel are one field'
    print(f'  {"desk":<18}{"<-document":<9}  {desk.name()}  L*={lstar(desk):6.2f}  '
          f'paper {paper} dL*={d_paper:5.2f}  window dL*={d_win:5.2f}{note}')
    # Then where the ladder starts, which on a near-black scheme is no longer the
    # window (JAN-471). Printed as its own row because the lift is the thing to
    # argue about when a floor figure is being settled, and because the row says
    # out loud which schemes it does nothing to -- every one above the floor.
    base = mod.flat_ladder_base()
    lift = next((n for n in range(mod.FLAT_LADDER_MAX_LIFT + 1)
                 if mod.flat_step(QColor(window), n).name() == base.name()), None)
    how = 'window' if base.name() == QColor(window).name() else f'lift+{lift}'
    note = ('' if lstar(base) >= min_lstar
            else f'  <-- still under L* {min_lstar} after '
                 f'{mod.FLAT_LADDER_MAX_LIFT} steps, the chrome is a black band')
    print(f'  {"ladder base":<18}{how:<9}  {base.name()}  L*={lstar(base):6.2f}  '
          f'floor L* {min_lstar}  window dL*={abs(lstar(base) - lstar(QColor(window))):5.2f}'
          f'  desk dL*={abs(lstar(base) - lstar(desk)):5.2f}{note}')
    prev = None
    for n in (0, 1, 2, 3):
        c = mod.flat_step(base, n)
        rung = NAMES.get(n, f'(spare {n})')
        gap = '' if prev is None else f'dL*={lstar(c) - lstar(prev):+5.2f}'
        note = ''
        if prev is not None and c.name() == prev.name():
            note = '  <-- same colour, rung lost'
        elif n in rungs and prev is not None and abs(lstar(c) - lstar(prev)) < min_dl:
            note = f'  <-- under dL* {min_dl}'
        if c.name() == desk.name():
            note += ('  (the desk lands here; panels and cards never meet it -- '
                     'see flat_desk_colour -- but the menu bar now does, JAN-743)')
        print(f'  {rung:<18}step({n:>2})  {c.name()}  L*={lstar(c):6.2f}  {gap}{note}')
        prev = c
'''
    r = subprocess.run([sys.executable, "-c", probe,
                        str(ROOT / "apps" / "paint" / "paint.py"), TABLE],
                       capture_output=True, text=True, timeout=300)
    print(r.stdout.strip())
    if r.returncode:
        print(r.stderr.strip(), file=sys.stderr)
    return r.returncode


def gradient_sites(app: str, tree: ast.AST) -> int:
    """QLinearGradient calls inside one of the three CHROME functions."""
    found = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or (app, node.name) not in CHROME:
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and getattr(sub.func, "id", None) == "QLinearGradient":
                found += 1
    return found


def app_sheets(app: str):
    """The app's own stylesheets -- the kit's are the kit's business.

    `flat_swatch` spells the one hairline the look keeps, and `flat_list` and
    friends spell the three radii; counting the kit's copy of those in each app
    would be counting this file's own rules seven times over and calling them
    the app's.
    """
    text = source(app)
    lines = text.splitlines()
    lo = next((i for i, ln in enumerate(lines, 1) if ln.startswith(BEGIN)), 0)
    hi = next((i for i, ln in enumerate(lines, 1) if ln.startswith(END)), 0)
    return [(line, s) for line, s in stylesheets(app)
            if s and not (lo <= line <= hi)]


def exempt(app: str, rule: str) -> str | None:
    """Why this rule is allowed its line, or None if it is not."""
    return next((why for a, tok, why in OUTLINE_EXEMPT if a == app and tok in rule),
                None)


def outlines(app: str, sheet: str) -> int:
    """Outlines in one sheet, counted rule by rule.

    Per rule and not per sheet, because the launcher is one sheet of thirty
    rules: excusing `#popuproot` its window edge has to excuse that rule and not
    every border in the same string.
    """
    return sum(len(OUTLINE.findall(rule)) for rule in re.split(r"(?<=\})", sheet)
               if not exempt(app, rule))


def stray_radii(app: str) -> list[str]:
    """Radii in the app's own sheets that are not a radius Qt will honour.

    The three tokens are still three, but only two of them can be a literal in
    a sheet. `FLAT_R_PILL` cannot: Qt honours a border-radius up to half the box
    and silently drops anything over it, so `border-radius: 999px` on a 24px
    button is a square corner and not a pill (measured, JAN-216 -- 12px rounds,
    13px does not). A pill goes through `flat_pill(px)` instead, which is
    arithmetic and so has to be interpolated, which in turn means it leaves no
    digits here for `RADIUS` to match. That is the whole mechanism: a literal
    pill radius in an app sheet is by construction one nobody has measured.

    WEBcreator's and PAGEdesigner's generated site CSS keeps its 999px and is
    correct, because a browser does clamp -- and it never reaches this function,
    since `app_sheets()` only offers what is handed to `setStyleSheet` or to the
    kit. The web output is a document (spec R10).
    """
    out = []
    for line, sheet in app_sheets(app):
        for m in RADIUS.finditer(sheet):
            px = int(m.group(1))
            if px in RADIUS_OK:
                continue
            why = ("Qt does not clamp an over-large radius, it drops it -- this "
                   "draws a square" if px == FLAT_R_PILL else
                   "not one of the kit's radii")
            out.append(f"{app}.py:{line}: border-radius:{px}px -- R5, {why}; "
                       f"flush is 0, a card is 6, a pill is flat_pill(px)")
    return out


def bar_levels(app: str) -> list[str]:
    """Any app call that puts a toolbar on a rung of its own.

    JAN-535 items 1 and 2: there is one grey that chrome bars wear
    (`FLAT_BAR_LEVEL`), and in PAGEdesigner the bars and the borders inside a
    dock are literally the same token so that they cannot drift apart. An app
    that passes its own `level` to `flat_toolbar` has taken that decision again,
    locally -- which is the state this change found. Four of PAGEcreator's bars
    and three of WEBcreator's were on `level=1`, commented *"inside a panel, so
    the panel's own tone"*, so a bar inside a panel was a different grey from the
    bar across the top of the same window.

    `flat_header`, `flat_list` and `flat_card` are deliberately **not** here. A
    panel that sits on a raised card shifts every rung in it together, which is a
    relative placement rather than a second opinion about the bars -- the
    launcher's Recent/Filelist headers are the documented case. A toolbar has no
    such case in this suite: a bar is a bar wherever it is hung.

    `flat_menubar` is here too since JAN-743, for the same reason and not a new
    one: Jan asked for the menu bar to be *"same grey as the highlighted ruler"*,
    the ruler wears `FLAT_BAR_LEVEL`, and so now does the bar -- so an app
    spelling out a rung of its own is once again one bar's worth of drift.

    The kit's own `def` line carries a default and is not a call, so taking the
    kit block out leaves only what the app asked for.
    """
    text = source(app)
    block = kit_block(text)
    if block:
        text = text.replace(block, "")
    out = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call):
            continue
        fn = getattr(node.func, "id", None)
        if fn not in ("flat_toolbar", "flat_menubar"):
            continue
        if (len(node.args) > 1) or any(k.arg == "level" for k in node.keywords):
            out.append(f"{app}.py:{node.lineno}: {fn}() is given a level "
                       f"of its own -- every chrome bar wears FLAT_BAR_LEVEL so "
                       f"they cannot drift apart a bar at a time (JAN-535)")
    return out


def counts(app: str) -> dict:
    text = source(app)
    tree = ast.parse(text)
    sheets = [s for _, s in app_sheets(app)]
    outline = sum(outlines(app, s) for s in sheets)
    bevels = len(BEVEL.findall(text))
    return {
        "outline": outline,
        "bevel": bevels,
        "radius": len(stray_radii(app)),
        "gradient": gradient_sites(app, tree),
        "scrollbar": sum(len(SCROLLBAR.findall(s)) for s in sheets),
        "menubar": sum(len(MENUBAR.findall(s)) for s in sheets),
    }


def applied(app: str) -> dict:
    """How many surfaces go through each part of the kit.

    Counted as calls, so a mention in a comment is not a flattened list and the
    kit's own `def flat_list` is not one either. The kit's internal calls -- the
    `flat_desk_colour` inside `flat_desk` -- would double-count, so the block is
    taken out before parsing.
    """
    text = source(app)
    block = kit_block(text)
    if block:
        text = text.replace(block, "")
    names = [getattr(n.func, "id", None) for n in ast.walk(ast.parse(text))
             if isinstance(n, ast.Call)]
    return {rule: sum(names.count(fn) for fn in fns) for rule, fns in RATCHET.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--counts", action="store_true",
                    help="print the ratchet table as the checkout stands")
    ap.add_argument("--ladder", action="store_true",
                    help="print the tone ladder measured on each reference palette")
    ap.add_argument("--write", action="store_true",
                    help="stamp KIT into every app (after the VERSION line)")
    ap.add_argument("--live", action="store_true",
                    help="also import each app and use its kit (needs PySide6)")
    ap.add_argument("--pd", metavar="DIR",
                    help="also hold the glass table to PAGEdesigner's at DIR")
    args = ap.parse_args()

    if args.write:
        return write()

    if args.ladder:
        return ladder()

    if args.counts:
        print("REMAINING = {")
        for app in APPS:
            c = counts(app)
            print(f'    "{app}": {{' + ", ".join(f'"{k}": {c[k]}' for k in
                  ("outline", "bevel", "radius", "gradient", "scrollbar",
                   "menubar")) + "},")
        print("}")
        print("APPLIED = {")
        for app in APPS:
            a = applied(app)
            print(f'    "{app}": {{' + ", ".join(f'"{k}": {a[k]}' for k in RATCHET)
                  + "},")
        print("}")
        return 0

    faults: list[str] = glass_faults(args.pd)
    for app in APPS:
        src = ROOT / "apps" / app / f"{app}.py"
        if not src.is_file():
            faults.append(f"{app}: {src.relative_to(ROOT)} is missing")
            continue
        text = source(app)

        block = kit_block(text)
        if block is None:
            faults.append(f"{app}: no flat chrome kit -- run tools/check-flat.py --write")
        elif block != KIT:
            faults.append(f"{app}: its copy of the flat chrome kit has drifted from "
                          f"tools/check-flat.py -- run --write")

        faults += bar_levels(app)

        for m in ZEBRA.finditer(text):
            faults.append(f"{app}: {m.group(0)} -- R4, a list is one unbroken fill "
                          f"(flat_list(), no striping)")
        for line, sheet in app_sheets(app):
            for m in SEL_BOX.finditer(sheet):
                faults.append(f"{app}.py:{line}: {' '.join(m.group(0).split())} -- R4, "
                              f"hover and selection are tone lifts, not outlines")

        have, want = counts(app), REMAINING[app]
        for rule in ("outline", "bevel", "radius", "gradient", "scrollbar",
                     "menubar"):
            if have[rule] > want[rule]:
                faults.append(f"{app}: {have[rule]} {rule} site(s), budget is "
                              f"{want[rule]} -- a new one went in")
                if rule == "radius":
                    faults += stray_radii(app)   # which ones, and why they fail
            elif have[rule] < want[rule]:
                faults.append(f'{app}: {rule} is down to {have[rule]}; set '
                              f'REMAINING["{app}"]["{rule}"] = {have[rule]}')
        done, was = applied(app), APPLIED[app]
        for rule in RATCHET:
            if done[rule] < was[rule]:
                faults.append(f"{app}: {done[rule]} flat_{rule}-style call(s), was "
                              f"{was[rule]} -- a surface went back to drawing its own "
                              f"chrome")
            elif done[rule] > was[rule]:
                faults.append(f'{app}: {done[rule]} {rule} call(s) now; set '
                              f'APPLIED["{app}"]["{rule}"] = {done[rule]}')

    if args.live:
        try:
            import PySide6                                        # noqa: F401
        except ImportError:
            print("note: PySide6 is not installed here, so --live was skipped")
        else:
            notes = []
            for app in APPS:
                faults += live(app)
                if app in GLASS_APPS:
                    faults += live_glass(app)
                    faults += live_glass_first_frame(app)
                bad, note = live_menubar(app)
                faults += bad
                if note:
                    notes.append(note)
            # Say out loud whether the real style had anything to push against.
            # A `tame` row is not a failure and is not a pass either: it is this
            # machine having no `darkly`, and the hostile-palette fixture inside
            # `live()` is what is holding the line there (JAN-218).
            tame = [n for n in notes if n.endswith("tame")]
            if tame:
                print(f"note: QT_QPA_PLATFORMTHEME=kde left the menu bar alone on "
                      f"{len(tame)} of {len(notes)} app(s) here, so that run proves "
                      f"nothing on this machine -- {tame[0].split(': ', 1)[1]}")

    if faults:
        print(f"{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        print("\nThe look is JAN-204's `flat-design-spec`: tone steps instead of lines,"
              "\nlists as one unbroken fill, three radii, no chrome gradient, no shadow."
              "\nTones come from flat_step()/flat_tone() so they follow the desktop;"
              "\n--counts prints the table to paste back when a rule's budget falls.",
              file=sys.stderr)
        return 1

    left = sum(v for app in APPS for v in REMAINING[app].values())
    through = sum(v for app in APPS for v in APPLIED[app].values())
    print(f"glass: OK -- {len(GLASS_APPS)} apps carry the same glass kit, "
          f"its table is {GLASS_TABLE.relative_to(ROOT)}")
    print(f"flat: OK -- {len(APPS)} apps carry the same kit, "
          f"{through} surfaces through it, "
          f"{left} site(s) still to flatten")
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
        if app in GLASS_APPS:
            glass = f"{GLASS_BEGIN}\n{GLASS}{GLASS_END}\n"
            if GLASS_BEGIN in out and GLASS_END in out:
                head, rest = out.split(GLASS_BEGIN, 1)
                out = head + glass + "\n" + rest.split(GLASS_END, 1)[1].lstrip("\n")
            else:
                head, rest = out.split(END, 1)
                rest = rest.split("\n", 1)[1]
                out = head + END + "\n\n" + glass + "\n" + rest.lstrip("\n")
        if out != text:
            path.write_text(out, encoding="utf-8")
            print(f"{app}: kit written")
        else:
            print(f"{app}: kit already current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
