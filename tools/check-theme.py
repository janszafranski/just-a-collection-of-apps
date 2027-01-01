#!/usr/bin/env python3
"""Does every app still take its colours from the desktop?

Jan's session is a Material You scheme regenerated from his wallpaper, so a
colour written into an app is a colour that will be wrong by the next
wallpaper. On 3 December 2026 the whole suite moved to palette() references
for chrome; this is what stops the next hand-written #2b2f36 from creeping
back in unnoticed, the way a banner read DRAWmaster three times in one day
because nothing was watching.

    tools/check-theme.py            # non-zero if a new hardcoded chrome colour appears
    tools/check-theme.py --live     # also resolve the kit against both fixtures
    tools/check-theme.py --write    # stamp the desktop theme kit into the apps

Three jobs now, because "follows the desktop" turned out to have two halves.

**No literals in chrome.** `setStyleSheet(...)` calls are read out of the app
sources with `ast` rather than by grepping lines, so a sheet split over several
lines or built from a constant is still seen as one string.

It is not a ban on colour. Four kinds of colour are legitimate and are allowed
by name, because each is something other than chrome:

  paper      the document's own surface — a page is white because paper is
  letterbox  the black a video sits in
  signal     a state: mute, record, the playhead, "update available", a warning
  swatch     a colour button showing the colour it is

Anything else — a panel, a bar, a border, a label, a desk — belongs to the
desktop, and writing a literal into it is what this catches.

**Something has to fill the palette.** cfa119f put every chrome colour onto a
palette() reference and that, on its own, changed nothing: under Hyprland no
platform theme fills Qt's palette, so all seven apps resolved to Fusion's
#efefef grey while Jan's session was black (JAN-206, measured). `KIT` below is
the resolver that fills it, stamped one copy per app by `--write` exactly the
way `check-flat.py` stamps the flat chrome kit, and checked here for drift.

**And the resolver has to resolve.** `--live` runs it against the two fixtures
in `tools/fixtures/`, so a regression to grey fails a check instead of being
noticed in a screenshot a fortnight later.
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS_DIR = os.path.join(REPO, 'apps')
FIXTURES = os.path.join(REPO, 'tools', 'fixtures')

#: Every app that has chrome, as check-flat.py lists them: drawartist is an
#: empty shim and page_assets.py / page_templates.py are data modules.
APPS = [
    'collectionofapps',
    'digitalartist',
    'draw',
    'movie',
    'pagecreator',
    'paint',
    'socialscheduler',
    'webcreator',
]

#: A colour literal in a stylesheet: #abc, #aabbcc, or a CSS colour word.
COLOUR = re.compile(r'#[0-9a-fA-F]{3,8}\b|\b(?:gray|grey|white|black|red|silver)\b(?=\s*[;\'"}]|$)')

#: What a stylesheet is allowed to say in so many words, and why. Matched
#: against the *whole* sheet text: a sheet that mentions one of these is this
#: kind of thing and is left alone.
ALLOWED = (
    # paper and letterbox — the document, not the window
    ('QFrame{background:#fff', 'paper: the page in the preview'),
    ("background:#ffffff;border:1px solid palette(dark)", 'paper: a page thumbnail'),
    ('background:black', 'letterbox: the video frame'),
    # PAINTcanvas's desk, and the one chrome colour in the suite that is
    # deliberately held still across a scheme change (JAN-757). Jan asked for
    # "dark grey in both light/dark modes": a picture's colours are judged
    # against the desk they sit on, so a desk the desktop moves from #000000 to
    # #e5e5e5 shows him the same photograph two different ways. The tone is
    # argued at `CANVAS_DESK` in apps/paint/paint.py, which is the only place it
    # is written.
    ('#303030', 'canvas: the desk a picture is judged against, one tone in both schemes'),
    # `background:#111` was here too, for two surfaces that had each invented a
    # near-black of their own. JAN-219 measured them: the Trim dialog's was dL*
    # 1.43 off its own dialog on Jan's scheme, under the look's 2.0 floor, and
    # the storyboard's was an empty slot pretending to be a film. One is now the
    # same black as every other letterbox and the other paints nothing at all,
    # so there is one spelling of the film left and the exception goes with it.
    # signals — states, which have to stay recognisable in any theme
    ('#c0392b', 'signal: update available / a warning'),
    ('#d9483b', 'signal: update available, hovered'),
    ('#e04b4b', 'signal: recording'),
    ('#b06a1e', 'signal: a caution note'),
    ('rgba(192,57,43,.95)', 'signal: the close button'),
    ('#27ae60', 'signal: text fits'),
    # the row badge sits on the banner artwork rather than on the window, and
    # artwork does not change with the theme
    ('#rowbadge', 'artwork: a label drawn on the banner'),
)

#: Colour written by the app from a value it is showing rather than choosing:
#: a swatch is the colour it is. These are f-strings, so the literal in the
#: source is the ink ON the swatch, picked for contrast against it.
SWATCH = re.compile(r'\{c\.name\(\)\}|\{col\.name\(\)\}|\{hexc\}|\{hexv\}|\{initial\}|%s|'
                    r'\{self\.[a-z_]+\.name\(\)\}|background:\{')

BEGIN = "# --- desktop theme kit -- generated by tools/check-theme.py --write -----------"
END = "# --- end desktop theme kit ----------------------------------------------------"

# =============================================================================
# The kit. Change it here and run --write; there is nowhere else to change it.
#
# It takes its own imports under private names so that it is the same text in
# all seven apps regardless of what each one happens to import at the top --
# the flat chrome kit and the font classifier block do the same, for the same
# reason.
# =============================================================================
KIT = r'''# The desktop's light/dark, taken from the desktop (JAN-206). Jan, on JAN-204:
# *"they should pick up the light/dark automatically... as that is what the WEB
# app did when I tested it on windows dark"* -- a browser follows the OS through
# prefers-color-scheme, and this is the Qt equivalent of that.
#
# cfa119f moved every chrome colour onto a palette() reference. That was right
# and, by itself, did nothing: under Hyprland no platform theme fills Qt's
# palette, so every reference resolved to Fusion's #efefef grey while the
# session was black. Jan's machine says "dark" in three places and the one place
# Qt reads -- the xdg portal's org.freedesktop.appearance color-scheme -- says
# "no preference" (uint32 0). The measurements are on JAN-206.
#
# So the palette is built here, from the file the desktop actually writes:
# ~/.local/state/caelestia/scheme.json, 110 Material You roles regenerated from
# the wallpaper. Reading it gets the polarity *and* his real colours in one
# move, instead of a second hand-maintained dark stylesheet -- which is what
# cfa119f removed and is not coming back.
#
# The portal is still honoured, through QStyleHints.colorSchemeChanged. That is
# the path that works on Windows, macOS and any desktop that publishes the
# setting, so the suite follows "windows dark" there without this file existing.
import json as _TJson, os as _TOs, re as _TRe
from PySide6.QtCore import (QFileSystemWatcher as _TWatcher, QObject as _TObject,
                            QTimer as _TTimer, Qt as _TQt, Signal as _TSignal)
from PySide6.QtGui import (QActionGroup as _TActionGroup, QColor as _TColor,
                           QPalette as _TPalette)
from PySide6.QtWidgets import (QApplication as _TApp, QMenu as _TMenu,
                               QToolButton as _TToolButton)

#: Follow the desktop, or override it. `auto` is the default and the whole point
#: of the ticket: automatic is not something Jan should have to go and find.
THEME_MODES = ('auto', 'light', 'dark')
THEME_LABELS = {'auto': 'Follow desktop', 'light': 'Light', 'dark': 'Dark'}

#: The override, once for the whole suite rather than seven times -- the same
#: argument as ~/.local/share/justapps/recents.json being one recents list.
THEME_SETTINGS = _TOs.path.expanduser('~/.local/share/justapps/theme.json')

#: What another kit may add to this one, and the only two places it may: a
#: 'palette' hook is handed (palette, 'dark'|'light') on every apply and returns
#: the palette to wear, and a 'menu' hook is handed each Appearance menu once it
#: has its three modes, and a 'repolish' hook is called at the end of every
#: `theme_repolish`. Empty in an app that carries nothing else; the glass kit
#: (JAN-1138) adds one of each: its text colours, its Glass switch, and its rules
#: on the end of the main window's sheet.
THEME_HOOKS = {'palette': [], 'menu': [], 'repolish': []}

#: Where Window comes from, in order of preference. Named separately because
#: `theme_palette_from_scheme` also asks it "is there a window colour at all?",
#: and the two must not be able to disagree about the answer.
THEME_WINDOW_ROLES = ('surfaceContainer', 'surfaceContainerLow',
                      'surfaceContainerHigh', 'surface', 'background')

#: QPalette role <- the first scheme role that the file actually carries.
#:
#: `surfaceContainer` is Window, not `background` -- JAN-208. Qt's Window is a
#: panel/window background; Material You's `background` is the backdrop *behind*
#: everything and is where the desk rung comes from. Mapping `background` onto
#: Window left no headroom under it on Jan's own scheme, whose `background` is
#: pure #000000: `flat_step(-1)` clamped and handed the base back, so the canvas
#: stage and the dock beside it were one unbroken black field (dL* 0.00) exactly
#: where the screenshot Jan pointed at has a clear edge. Off `surfaceContainer`
#: the desk rung lands on #000000 -- mocha's own `background`, the relationship
#: the screenshot has -- and all four rungs separate. Measured on JAN-208.
#:
#: The chain never falls through to `background` while any container role exists,
#: because landing there is the collapse this mapping exists to avoid. A scheme
#: carrying nothing but `background` reaches it and has no desk rung, which is a
#: property of that scheme rather than of this table; caelestia's 110 roles and
#: matugen's 50 both carry `surfaceContainer`.
#:
#: Base is `surfaceContainerHigh`, the role `surfaceContainer` vacated. JAN-208
#: offered `surface` or `surfaceContainerLow`; both were measured and both go
#: the wrong way. Against the new Window they sit *away* from the text colour in
#: both polarities -- `surface` dL* -3.64 on mocha and +3.99 on the light fixture,
#: `surfaceContainerLow` -0.89 and +1.96 -- so a text field would recede behind
#: its own panel, and on mocha `surfaceContainerLow` is a 0.89 near-collapse of
#: exactly the kind this remap is undoing. `surfaceContainerHigh` is the only
#: candidate that steps *toward* the text colour in both polarities (+2.68 on
#: mocha, -2.10 on the light fixture), which is the direction the whole tone
#: ladder is defined in. It reads the same way in Material You's own terms: a
#: field sitting on a panel is one container step above it, not below.
#:
#: It now equals AlternateBase, and that is wanted rather than tolerated: spec
#: R4 says a list is one unbroken fill, so a zebra stripe that cannot be seen is
#: the correct amount of zebra stripe.
#:
#: WindowText follows Window off `background` for the same reason -- `onSurface`
#: is the contrast pair the scheme designed for a surface role. Both fixtures
#: give onSurface and onBackground the same value, so nothing moves today; the
#: point is that it cannot drift apart on a scheme where they differ.
#:
#: Mid and Dark are the one place this reads the spec rather than quoting it:
#: JAN-206 says outline -> Mid/Dark, but giving both roles one colour makes
#: every `palette(mid)` -> `palette(dark)` hover in the suite invisible. So Mid
#: is the quieter outlineVariant and Dark the stronger outline, which is also
#: the right way round in Qt's own terms in both polarities: on a light scheme
#: outline is the darker of the two, on a dark scheme it is the more prominent.
#: Ratified on JAN-208, so it is not a deviation any more.
THEME_ROLES = (
    ('Window',          THEME_WINDOW_ROLES),
    ('WindowText',      ('onSurface', 'onBackground')),
    ('Base',            ('surfaceContainerHigh', 'surfaceContainerHighest',
                         'surfaceBright', 'surface')),
    ('AlternateBase',   ('surfaceContainerHigh', 'surfaceContainer')),
    ('Text',            ('onSurface', 'onBackground')),
    ('Button',          ('surfaceContainerHigh', 'surfaceContainer', 'surface')),
    ('ButtonText',      ('onSurface', 'onBackground')),
    ('Light',           ('surfaceBright', 'surfaceContainerHighest')),
    ('Midlight',        ('surfaceContainerHighest', 'surfaceContainerHigh')),
    ('Mid',             ('outlineVariant', 'outline')),
    ('Dark',            ('outline', 'outlineVariant')),
    ('Shadow',          ('shadow',)),
    ('Highlight',       ('primary',)),
    ('HighlightedText', ('onPrimary',)),
    ('ToolTipBase',     ('surfaceContainerHighest', 'surfaceContainer')),
    ('ToolTipText',     ('onSurface', 'onBackground')),
    ('PlaceholderText', ('onSurfaceVariant', 'outline')),
    ('Link',            ('primary',)),
    ('LinkVisited',     ('tertiary', 'secondary')),
    ('BrightText',      ('error',)),
)

#: Greyed-out text and surfaces, so a disabled control is quiet rather than
#: invisible on a near-black window.
THEME_DISABLED = (
    ('WindowText',      ('outline', 'outlineVariant')),
    ('Text',            ('outline', 'outlineVariant')),
    ('ButtonText',      ('outline', 'outlineVariant')),
    ('Base',            ('surfaceContainerLow', 'surfaceContainer')),
    ('Button',          ('surfaceContainer', 'surface')),
    ('Highlight',       ('surfaceContainerHigh', 'surfaceContainer')),
    ('HighlightedText', ('onSurfaceVariant', 'outline')),
)

#: The accent roles, and where a *mirrored* palette takes them from instead of
#: from `theme_mirror` (JAN-743).
#:
#: Mirroring lightness is right for a surface. A surface is near-neutral, so
#: 255 - l moves it and leaves it the colour it was: Window #0d0d0d -> #f2f2f2,
#: L* 3.64 -> 95.49, which is the mirror of the lightness and nothing else.
#:
#: An accent is not a surface, and Jan found it: *"the highlight on the app in
#: 'lightmode' is dark blue, rather than the correct system colour"*. Two things
#: go wrong at once and both are measured on his own scheme. Material You's
#: primary is tone 80 on a dark scheme and tone 40 on a light one, so the light
#: one is not the dark one upside down to begin with; and HSL saturation is
#: *relative* to lightness, so a pale tint mirrors into a vivid shade. His
#: primary #c2c1ff is L* 80.1 and mirrors to #00003e at L* 3.1 -- not the L* 19.9
#: even a lightness mirror would ask for, but a near-black fill, with his own
#: window text unreadable on it at dL* 5.8. That is the dark blue, and it is also
#: the dark-over-dark he reported in the same breath.
#:
#: The scheme carries the answer already, under Material You's own name for it:
#: `inversePrimary` *is* primary for the opposite polarity. On the dark fixture
#: it is #595992, L* 40.2, against the light fixture's own primary at L* 39.9; on
#: the light fixture it is #ffb77a, L* 79.9, against the dark fixture's L* 80.1.
#: A third of an L* either way, so this is the desktop's figure and not one this
#: file invented -- which is the whole of JAN-206 and the reason there is no
#: literal here to tune.
#:
#: The ink that goes on it comes from the scheme too, in `theme_mirror_accent`:
#: whichever of its two surface extremes reads on the new fill, by contrast ratio
#: rather than by lightness -- `theme_contrast` is where that distinction turns
#: out not to be pedantry on this exact pair.
#: A scheme carrying no `inversePrimary` keeps the mirrored accent, because a
#: wrong-looking highlight is better than one with no relationship to the scheme
#: at all; both fixtures carry it, as do caelestia's 110 roles and matugen's 50.
THEME_MIRROR_ROLES = (
    ('Highlight', ('inversePrimary',)),
    ('Link',      ('inversePrimary',)),
)

#: Where the ink on a mirrored accent comes from: the scheme's two surface
#: extremes, of which the one with more contrast against the new fill wins.
#: Named rather than inlined so that the pair being chosen between is visible.
THEME_ACCENT_INK = ('onSurface', 'onBackground', 'surface', 'background')


def theme_scheme_path():
    """The file the desktop writes its live scheme into.

    caelestia and matugen regenerate it from Jan's wallpaper, so it is the one
    thing on the machine that knows the polarity *and* the colours.
    JUSTA_SCHEME_FILE points it somewhere else, which is how
    tools/check-theme.py --live drives it from a fixture and how a light scheme
    can be tried on without anybody touching his desktop settings.
    """
    override = _TOs.environ.get('JUSTA_SCHEME_FILE')
    if override:
        return override
    state = _TOs.environ.get('XDG_STATE_HOME') or _TOs.path.expanduser('~/.local/state')
    return _TOs.path.join(state, 'caelestia', 'scheme.json')


def theme_polarity(col):
    """'dark' or 'light' for a window colour -- by lightness, never by a name.

    A scheme called catppuccin-mocha is not dark because of what it is called;
    it is dark because its background is #000000. The same measurement decides
    for a GTK colour or a KDE one, so every source in the fallback chain is
    judged the same way, and `theme_mirror` below mirrors the very quantity
    this threshold is on.
    """
    return 'dark' if _TColor(col).lightnessF() < 0.5 else 'light'


def theme_mirror(col):
    """`col` with its lightness mirrored, hue and saturation untouched.

    This is only used for an explicit Light/Dark override that the scheme on
    disk cannot answer -- Jan asking for a dark app on a light desktop. Doing it
    uniformly to every role is the point: mirroring lightness mirrors luminance,
    so a contrast pair the scheme designed (primary against onPrimary) stays a
    contrast pair instead of being replaced by a colour this file invented.
    """
    c = _TColor(col)
    h, s, l, a = c.getHsl()
    out = _TColor()
    out.setHsl(max(0, h), s, 255 - l, a)
    return out


def theme_contrast(a, b):
    """WCAG contrast ratio between two colours, 1.0 (same) to 21.0 (black/white).

    `theme_polarity` decides which end of the range a colour is at and
    `lightnessF` is good enough for that. Choosing the ink for a fill is a
    different question and needs the perceptual answer: on the mirrored mocha
    accent #595992, HSL lightness puts #000000 marginally further away than
    #e5e1e7, while the contrast ratios are 3.27 and 4.97 -- so the measure that
    is good enough for a polarity picks the unreadable one here. Measured on
    JAN-743, which is where that ink became something this file chooses at all.
    """
    def y(col):
        c = _TColor(col)
        def lin(v):
            v /= 255.0
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        return (0.2126 * lin(c.red()) + 0.7152 * lin(c.green())
                + 0.0722 * lin(c.blue()))
    lo, hi = sorted((y(a), y(b)))
    return (hi + 0.05) / (lo + 0.05)


def theme_read_scheme(path=None):
    """The desktop's scheme as {'mode': str, 'colours': {role: '#rrggbb'}}.

    None if there is no such file, it is not JSON, or it carries no colours --
    every one of which is an ordinary situation on another machine, not a fault.
    caelestia writes the colours without a leading '#', so they are normalised
    here rather than at each of the twenty-odd use sites.
    """
    try:
        with open(path or theme_scheme_path(), encoding='utf-8') as fh:
            data = _TJson.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get('colours') or data.get('colors') or {}
    colours = {}
    for role, value in raw.items():
        if not isinstance(value, str):
            continue
        text = value.strip()
        col = _TColor(text if text.startswith('#') else '#' + text)
        if col.isValid():
            colours[role] = col.name()
    if not colours:
        return None
    mode = data.get('mode')
    return {'mode': mode if mode in ('light', 'dark') else None, 'colours': colours}


def theme_palette_from_scheme(scheme):
    """A QPalette built from a scheme dict, or None if it has no window colour."""
    colours = scheme['colours']

    def pick(names):
        for n in names:
            if n in colours:
                return _TColor(colours[n])
        return None

    if pick(THEME_WINDOW_ROLES) is None:
        return None                         # the one role the rest is hung off
    pal = _TPalette()
    for role, names in THEME_ROLES:
        col = pick(names)
        if col is not None:
            pal.setColor(getattr(_TPalette, role), col)
    for role, names in THEME_DISABLED:
        col = pick(names)
        if col is not None:
            pal.setColor(_TPalette.Disabled, getattr(_TPalette, role), col)
    return pal


def theme_mirror_palette(pal, scheme=None):
    """Every role in every group, mirrored. See `theme_mirror`.

    With the `scheme` the palette was built from, the accent roles are then put
    back on the scheme's own opposite-polarity accent rather than left on the
    mirror -- `THEME_MIRROR_ROLES` is why, and `theme_mirror_accent` is how. The
    argument is optional because the other caller is mirroring Qt's palette,
    where there is no scheme to ask.
    """
    out = _TPalette(pal)
    for group in (_TPalette.Active, _TPalette.Inactive, _TPalette.Disabled):
        for role, _ in THEME_ROLES:
            r = getattr(_TPalette, role)
            out.setColor(group, r, theme_mirror(pal.color(group, r)))
    if scheme is not None:
        theme_mirror_accent(out, scheme)
    return out


def theme_mirror_accent(pal, scheme):
    """Put a mirrored palette's accent back on the scheme's own, in place.

    Active and Inactive only: Disabled's Highlight is a *surface* role
    (`THEME_DISABLED`), and mirroring a surface is the thing that works.

    See `THEME_MIRROR_ROLES` for the measurements and for why `inversePrimary`
    is the right role to read rather than a lightness this file picks.
    """
    colours = scheme['colours']

    def pick(names):
        for n in names:
            if n in colours:
                return _TColor(colours[n])
        return None

    groups = (_TPalette.Active, _TPalette.Inactive)
    fill = None
    for role, names in THEME_MIRROR_ROLES:
        col = pick(names)
        if col is None:
            continue
        for group in groups:
            pal.setColor(group, getattr(_TPalette, role), col)
        if role == 'Highlight':
            fill = col
    if fill is None:
        return                              # no inversePrimary: keep the mirror
    # The ink on it: whichever of the scheme's two surface extremes reads on the
    # new fill. `theme_contrast` rather than lightness -- see the note there.
    inks = [c for c in (pick(THEME_ACCENT_INK[:2]), pick(THEME_ACCENT_INK[2:]))
            if c is not None]
    if not inks:
        return
    ink = max(inks, key=lambda c: theme_contrast(c, fill))
    for group in groups:
        pal.setColor(group, _TPalette.HighlightedText, ink)


def _theme_gtk_window_bg():
    """`@define-color window_bg_color #131317` out of matugen's gtk.css.

    Second in the chain because it is a colour rather than a preference: it says
    what the rest of the desktop is wearing even when nothing publishes a
    light/dark setting.
    """
    config = _TOs.environ.get('XDG_CONFIG_HOME') or _TOs.path.expanduser('~/.config')
    for name in ('gtk-4.0', 'gtk-3.0'):
        try:
            with open(_TOs.path.join(config, name, 'gtk.css'), encoding='utf-8') as fh:
                text = fh.read()
        except OSError:
            continue
        m = _TRe.search(r'@define-color\s+(?:window_bg_color|theme_bg_color)\s+'
                        r'(#[0-9a-fA-F]{3,8}|rgb[a]?\([^)]*\))\s*;', text)
        if m:
            col = _TColor(m.group(1)) if m.group(1).startswith('#') else None
            if col is None:
                nums = _TRe.findall(r'[\d.]+', m.group(1))[:3]
                if len(nums) == 3:
                    col = _TColor(*(int(float(n)) for n in nums))
            if col is not None and col.isValid():
                return col
    return None


def _theme_kde_window_bg():
    """`[Colors:Window] BackgroundNormal=32,35,38` out of kdeglobals."""
    config = _TOs.environ.get('XDG_CONFIG_HOME') or _TOs.path.expanduser('~/.config')
    try:
        with open(_TOs.path.join(config, 'kdeglobals'), encoding='utf-8') as fh:
            text = fh.read()
    except OSError:
        return None
    section = text.split('[Colors:Window]', 1)
    if len(section) != 2:
        return None
    m = _TRe.search(r'^BackgroundNormal\s*=\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)',
                    section[1].split('\n[', 1)[0], _TRe.M)
    if not m:
        return None
    col = _TColor(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return col if col.isValid() else None


def theme_desktop_polarity():
    """What the desktop says, from the first source that answers. None if none do.

    The order is JAN-206's: the portal first, because when it speaks it is both
    authoritative and live (it is what makes this work on Windows and macOS),
    then the colours the rest of the session is actually wearing.
    """
    hints = _TApp.styleHints()
    scheme = hints.colorScheme()
    if scheme == _TQt.ColorScheme.Dark:
        return 'dark'
    if scheme == _TQt.ColorScheme.Light:
        return 'light'
    for col in (_theme_gtk_window_bg(), _theme_kde_window_bg()):
        if col is not None:
            return theme_polarity(col)
    return None


def theme_repolish():
    """Re-apply every scheme-dependent stylesheet in the app, in this turn.

    Two jobs, and the suite needs both on the *first* switch rather than the next
    one.

    **Re-parse the sheets that name a palette role.** Measured on JAN-206, and it
    is the half of cfa119f nobody had seen yet: Qt resolves `palette(mid)` inside
    a stylesheet when the *sheet* is parsed and then keeps the colour. Changing
    the application palette afterwards does not reach it. So GRAPHICartist's
    canvas desk -- `QScrollArea{background:palette(mid)}` -- stayed on the dark
    scheme's #47464f with a light window behind it, while everything Qt draws
    itself had already repainted. Setting the same string again is enough to make
    Qt re-resolve it.

    **Re-run every recorded `flat_restyle`, whether or not its widget heard
    anything.** This is JAN-751, and it is why a tab bar was a style behind. A
    widget wearing a stylesheet has the sheet's own colours written into its
    palette by `QStyleSheetStyle::polish()`, so its resolved palette never moves
    and Qt sends it no palette event at all -- measured, a styled QTabBar heard
    zero events across an `app.setPalette()` where a plain QLabel beside it heard
    PaletteChange. With the filter mute, a kit surface used to be rebuilt only as
    a side effect of the walk above re-setting its sheet, which reaches it *only*
    if the sheet happens to name a role; `flat_menubar` and `flat_scroll` resolve
    every colour and name none, so those two waited for the posted
    ApplicationPaletteChange on their top-level anchor and arrived a turn late.
    Driving the restyles from here instead puts the whole app on the new scheme
    before this function returns.

    Order matters: the restyle recomputes the tones and sets the sheet, and only a
    sheet it did *not* rewrite still needs re-parsing for its `palette(...)`
    references -- so doing it second and skipping what already moved keeps this
    walk at roughly the cost it had.
    """
    for w in _TApp.allWidgets():
        try:
            before = w.styleSheet()
            restyle = getattr(w, '_flat_restyle', None)
            if restyle is not None:
                restyle()                   # the filter is mute; this is the path
            sheet = w.styleSheet()
        except RuntimeError:
            continue                        # deleted underneath us mid-walk
        if sheet and sheet == before and 'palette(' in sheet:
            w.setStyleSheet(sheet)
    for hook in THEME_HOOKS['repolish']:
        hook()


def theme_env_mode():
    """The mode JUSTA_THEME pins for this launch, or None if it pins nothing.

    A launcher sets it so that every window it opens comes up in one scheme, and
    while it is set the shared file does not get to overturn it: an override
    another application could overturn is not an override.
    """
    env = (_TOs.environ.get('JUSTA_THEME') or '').strip().lower()
    return env if env in THEME_MODES else None


def theme_saved_mode():
    """The mode the suite's file says, or None if it says nothing recognisable.

    Deliberately not theme_mode(), which answers "what mode is in force" and so
    has to fall back to 'auto'. None here means "no opinion", and no opinion is
    not a reason for a running window to change scheme -- the same rule the Qt
    build applies in SuiteTheme::Follower::check, so a file caught half-written
    cannot drag an open window to auto.
    """
    try:
        with open(THEME_SETTINGS, encoding='utf-8') as fh:
            saved = _TJson.load(fh).get('mode')
    except (OSError, ValueError, AttributeError):
        return None
    return saved if saved in THEME_MODES else None


def theme_mode():
    """'auto' / 'light' / 'dark': the mode in force before any menu choice.

    JUSTA_THEME wins for one launch; otherwise whatever was last chosen from the
    menu -- in this application or any other in the suite, including the Qt-built
    GRAPHICartist; otherwise auto, because following the desktop is the default.
    """
    env = theme_env_mode()
    if env is not None:
        return env
    saved = theme_saved_mode()
    return saved if saved is not None else 'auto'


def theme_save_mode(mode):
    """Remember the override across launches, for the whole suite."""
    if mode not in THEME_MODES:
        return
    try:
        _TOs.makedirs(_TOs.path.dirname(THEME_SETTINGS), exist_ok=True)
        with open(THEME_SETTINGS, 'w', encoding='utf-8') as fh:
            _TJson.dump({'mode': mode}, fh)
    except OSError:
        pass                                # a read-only home is not worth a dialog


def theme_resolve(mode='auto'):
    """(QPalette or None, 'dark'|'light', source) -- what the suite should wear.

    A None palette means "leave Qt's alone": nothing on this machine had an
    opinion, and inventing one would be worse than the platform default.
    """
    scheme = theme_read_scheme()
    pal, source = None, 'qt'
    if scheme is not None:
        pal = theme_palette_from_scheme(scheme)
        if pal is not None:
            source = 'scheme.json'
    if pal is not None:
        now = theme_polarity(pal.color(_TPalette.Window))
    else:
        now = theme_desktop_polarity()
        if now is not None:
            source = 'desktop'
            # Qt's own palette, and only its polarity decided elsewhere: if the
            # portal says dark then Qt has already produced a dark palette, and
            # if gtk.css is the one that answered then mirroring Qt's is still
            # better than a palette this file made up.
            pal = _TApp.palette()
            if theme_polarity(pal.color(_TPalette.Window)) != now:
                pal = theme_mirror_palette(pal)
        else:
            now = theme_polarity(_TApp.palette().color(_TPalette.Window))
    if mode in ('light', 'dark') and mode != now:
        # The scheme goes in only when it is what `pal` was built from: mirroring
        # Qt's palette against a scheme that could not fill one would put the
        # desktop's accent on a palette with none of its other colours in it.
        pal = theme_mirror_palette(pal if pal is not None else _TApp.palette(),
                                   scheme if source == 'scheme.json' else None)
        now, source = mode, source + ' (mirrored)'
    return pal, now, source


def theme_describe():
    """One line: which mode is in force, what it resolved to, and from where."""
    app = _TApp.instance()
    follower = getattr(app, '_justa_theme', None) if app is not None else None
    mode = follower.mode() if follower is not None else theme_mode()
    _, polarity, source = theme_resolve(mode)
    if mode == 'auto':
        return f'Following the desktop: {polarity}, from {source}'
    return f'{THEME_LABELS[mode]}, overriding the desktop — from {source}'


class _ThemeFollower(_TObject):
    """Keeps QApplication's palette equal to the desktop's, for as long as it runs.

    Three signals matter and they arrive differently. The portal's is a signal,
    so it is simply connected. The other two are files: the desktop's scheme,
    and the suite's shared mode file that every application here writes when the
    Appearance menu is used. Both are rewritten by writing a temp file and
    renaming it over the top -- matugen does it to the scheme, QSaveFile does it
    to the mode file from GRAPHICartist -- which breaks a watch on the path,
    since the inode being watched is gone after the first change. Hence the
    directory watches as well, and the re-watch on every wake: without them this
    follows exactly one change and then goes deaf.
    """

    #: The mode moved -- from this app's menu or from another app's (JAN-310).
    #: Emitted even when the palette does not move (auto to light on a light
    #: desktop), because the corner glyph names the mode, not the colours.
    modeChanged = _TSignal(str)

    def __init__(self, app):
        super().__init__(app)
        self._app = app
        self._mode = theme_mode()
        self._told = self._mode             # the mode modeChanged last announced
        self._wearing = None
        self._watcher = _TWatcher(self)
        self._watcher.fileChanged.connect(self._bump)
        self._watcher.directoryChanged.connect(self._bump)
        # matugen's rename shows up as several events in a row; one re-read per
        # burst is enough, and coalescing also means the file is finished being
        # written by the time it is read.
        self._settle = _TTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(120)
        self._settle.timeout.connect(self.apply)
        try:
            app.styleHints().colorSchemeChanged.connect(self._bump)
        except (AttributeError, RuntimeError):
            pass                            # older Qt: the file watch still works
        self._rewatch()
        self.apply()

    def mode(self):
        return self._mode

    def set_mode(self, mode):
        """Switch between Follow desktop / Light / Dark, and remember it."""
        if mode not in THEME_MODES or mode == self._mode:
            return
        self._mode = mode
        theme_save_mode(mode)
        self.apply()

    def _rewatch(self):
        # Two files, because a scheme can arrive from two directions: the
        # desktop rewrites its own, and any other application in the suite --
        # including the Qt-built GRAPHICartist -- rewrites the shared mode file.
        # The directory watch is load-bearing on both: matugen renames, and
        # GRAPHICartist writes through QSaveFile, which is also a rename.
        want = set()
        for path in (theme_scheme_path(), THEME_SETTINGS):
            want |= {p for p in (path, _TOs.path.dirname(path))
                     if _TOs.path.exists(p)}
        have = set(self._watcher.files()) | set(self._watcher.directories())
        for gone in have - want:
            self._watcher.removePath(gone)
        for fresh in want - have:
            self._watcher.addPath(fresh)

    def _bump(self, *_):
        self._settle.start()

    def apply(self):
        """Re-read everything and set the palette, if it has actually moved."""
        self._rewatch()
        # The mode file is shared, so another application may have rewritten it
        # since the last wake and self._mode would be stale -- which is what
        # made a scheme picked in GRAPHICartist arrive here only at the next
        # launch (JAN-310). Nothing to say leaves the mode where it is, and a
        # pinned JUSTA_THEME is not up for discussion.
        if theme_env_mode() is None:
            saved = theme_saved_mode()
            if saved is not None:
                self._mode = saved
        if self._mode != self._told:
            self._told = self._mode
            self.modeChanged.emit(self._mode)
        pal, polarity, _ = theme_resolve(self._mode)
        try:
            self._app.styleHints().setColorScheme(
                _TQt.ColorScheme.Dark if polarity == 'dark' else _TQt.ColorScheme.Light)
        except (AttributeError, RuntimeError):
            pass                            # a hint, and a no-op on some platforms
        if pal is None:
            return
        for hook in THEME_HOOKS['palette']:
            pal = hook(pal, polarity)
        # Setting the same palette again would still raise
        # ApplicationPaletteChange, and every flat_restyle() in the app would
        # rebuild its stylesheet for nothing.
        mark = tuple(pal.color(_TPalette.Active, getattr(_TPalette, r)).rgba()
                     for r, _ in THEME_ROLES)
        if mark == self._wearing:
            return
        first = self._wearing is None
        self._wearing = mark
        self._app.setPalette(pal)
        # ApplicationPaletteChange is *posted*, not sent: measured on JAN-751,
        # nothing at all had heard it by the line below and everything arrived on
        # the next turn of the event loop. The comment that used to sit here said
        # the opposite and left this walk mopping up after rebuilds that had not
        # happened yet, which is why a switch landed a turn -- or, for a widget
        # whose sheet pins its palette, a whole switch -- late. So this is not a
        # follow-up to the event; it is the apply, and it does the work itself.
        # Not on the first one: that runs before any window exists.
        if not first:
            theme_repolish()


    def reapply(self):
        """Wear the palette again although the desktop has not moved: for a
        'palette' hook whose answer has (THEME_HOOKS)."""
        if self._wearing is not None:
            self._wearing = ()
        self.apply()


def theme_follow_desktop(app=None):
    """Follow the desktop's light/dark from now on. Call once, before any window.

    Idempotent, and the follower is parented to the application, so there is no
    reference to keep hold of at the call site.
    """
    app = app or _TApp.instance()
    if app is None:
        return None
    follower = getattr(app, '_justa_theme', None)
    if follower is None:
        follower = _ThemeFollower(app)
        app._justa_theme = follower
    return follower


#: What each mode does, for the hover. Said as an effect and not as the name of
#: the mode: a tooltip reading "Light" on a control labelled Light is the defect
#: JAN-723 reported, and these three actions are in all seven apps twice over --
#: under View and behind the corner glyph -- so it was 42 controls hovering to
#: their own name (JAN-727). 'auto' is set live by refresh() below instead, which
#: says what following the desktop has resolved to at this moment.
THEME_HINTS = {
    'light': 'Override the desktop and use light window colours -- shared by '
             'every app in the suite',
    'dark': 'Override the desktop and use dark window colours -- shared by '
            'every app in the suite',
}


def theme_menu(parent=None, title='&Appearance'):
    """A Follow desktop / Light / Dark submenu, already wired to the follower.

    Returned rather than inserted, so each app puts it where its own menus make
    sense -- under View for the six with a menu bar, under the launcher's '?'.
    """
    menu = _TMenu(title, parent)
    menu.menuAction().setToolTip(
        'Follow the desktop\'s light or dark setting, or override it here')
    follower = theme_follow_desktop()
    group = _TActionGroup(menu)
    group.setExclusive(True)
    for mode in THEME_MODES:
        act = menu.addAction(THEME_LABELS[mode])
        act.setCheckable(True)
        if mode in THEME_HINTS:
            act.setToolTip(THEME_HINTS[mode])
        group.addAction(act)
        act.triggered.connect(lambda _checked=False, m=mode: (
            follower.set_mode(m) if follower is not None else None))
    # Say what following the desktop has actually resolved to, so "it is still
    # grey" can be read off the menu instead of out of a debugger. Re-ticked on
    # the way open as well, not only built: since JAN-310 the mode can be
    # changed by another application in the suite while this menu sits there, so
    # the tick it was built with is not necessarily the mode in force.
    def refresh():
        for act, mode in zip(menu.actions(), THEME_MODES):
            act.setChecked(follower is not None and follower.mode() == mode)
        menu.actions()[0].setToolTip(theme_describe())

    refresh()
    menu.aboutToShow.connect(refresh)
    menu.setToolTipsVisible(True)
    for hook in THEME_HOOKS['menu']:
        hook(menu)
    return menu


#: What the corner button shows for each mode. Glyphs rather than theme icons so
#: the button looks the same on Jan's desktop as in a bare session -- ticon()
#: lookups fall back per icon theme, and this one has to be recognisable before
#: it is pretty.
THEME_GLYPHS = {'auto': '◐', 'light': '☀', 'dark': '☽'}


def theme_button(parent=None):
    """A one-glyph Light/Dark/Follow-desktop control, for the corner of a window.

    Jan, on JAN-737: "Add light/dark/system to right end of menu bar on all apps
    (it is in a menu pulldown on WEB only)." It was in fact a pulldown in all
    seven -- he only found WEB's -- so the submenu was never the thing missing.
    The thing missing was a control you can see without opening a menu.

    The same `theme_menu()` hangs off the button, so there is still exactly one
    place the modes are listed and exactly one follower doing the work; this is
    a second way in, not a second implementation. InstantPopup because a split
    button would put the modes behind a four-pixel arrow, which is the other
    half of what Jan asked us to stop doing.

    Six apps install this with `theme_corner_button()`; the launcher has no menu
    bar and places it by hand beside its `?`, which is why building the button
    and installing it are two calls and not one.
    """
    btn = _TToolButton(parent)
    btn.setAutoRaise(True)
    btn.setPopupMode(_TToolButton.InstantPopup)
    btn.setMenu(theme_menu(btn))
    # The glyph is the control, so it gets the whole button: InstantPopup still
    # draws a drop-down arrow beside it under Fusion, which is the four-pixel
    # arrow above. No colour in here -- it only takes the subcontrol away, so
    # the button is still whatever the desktop paints it.
    btn.setStyleSheet('QToolButton::menu-indicator { image: none; width: 0; }')
    # The menu is reached through the button, so the button has to carry the
    # keyboard path too -- a corner widget is not in the menu bar's tab chain
    # by default.
    btn.setFocusPolicy(_TQt.TabFocus)
    follower = theme_follow_desktop()

    def refresh():
        mode = follower.mode() if follower is not None else 'auto'
        btn.setText(THEME_GLYPHS.get(mode, THEME_GLYPHS['auto']))
        btn.setToolTip('Appearance: %s\n%s' % (THEME_LABELS.get(mode, mode),
                                               theme_describe()))

    refresh()
    # Another app in the suite can change the mode while this window sits there
    # (JAN-310). _ThemeFollower has no signal to subscribe to, so the glyph is
    # re-read on the way into and out of the menu -- the same lazy re-tick
    # theme_menu() already does for its own check marks, for the same reason.
    btn.menu().aboutToShow.connect(refresh)
    btn.menu().aboutToHide.connect(refresh)
    # ...but not *only* there. A menu hides before the action it was closed by
    # fires, so the re-read on the way out read the mode being left, and the
    # glyph stayed one switch behind until the menu was next opened -- the one
    # difference between a switched window and one opened in that mode
    # (JAN-1006). The follower says when the mode moves, from anywhere.
    if follower is not None:
        def told(_mode):
            try:
                refresh()
            except RuntimeError:
                pass                        # the button went with its window
        follower.modeChanged.connect(told)
    return btn


def theme_corner_button(menubar, parent=None):
    """Put `theme_button()` on the right-hand end of a menu bar.

    Returns the button, or None if the app has no menu bar to hang it on.
    """
    if menubar is None:
        return None
    btn = theme_button(parent if parent is not None else menubar)
    menubar.setCornerWidget(btn, _TQt.TopRightCorner)
    btn.show()
    return btn
'''


def sheets(path):
    """Every string handed to setStyleSheet in one file, with its line.

    Three shapes, because an app has three ways of setting one. The plain
    `w.setStyleSheet(...)` call; a sheet assigned to a constant first, resolved
    here so a sheet split over forty lines is still seen as one string; and --
    since JAN-205 -- a sheet handed to the flat kit, either as the `build`
    function of `flat_restyle(w, build)` or as the `extra=` rules appended to
    one of the `flat_*` helpers. Those last two never reach `setStyleSheet` at
    the call site, so without them a sheet could move three lines and stop being
    watched, which would quietly undo what this check is for.
    """
    with open(path, encoding='utf-8') as fh:
        src = fh.read()
    tree = ast.parse(src, filename=path)
    consts = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    consts[t.id] = (node.value.value, node.lineno)
    #: Module-level SHOUTING names only, for the splicing below: a sheet kept in
    #: a constant is called THEME_QSS, and matching on any name at any depth
    #: means a local `w = '#f3eee8'` in some paper-drawing function gets spliced
    #: into every sheet whose builder happens to take a `w`.
    named = {t.id: (n.value.value, n.lineno) for n in tree.body
             if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
             and isinstance(n.value.value, str)
             for t in n.targets if isinstance(t, ast.Name) and t.id.isupper()}

    def sheet_at(node, line):
        """(line, text) for one sheet argument.

        Resolved through a constant where it is one; read back out of the source
        where it is not, with any sheet constant it mentions spliced on -- a
        `lambda w: THEME_QSS + f'...'` is one sheet in two pieces and both
        pieces have to be looked at.
        """
        if isinstance(node, ast.Name) and node.id in consts:
            text, at = consts[node.id]
            return (at, text)
        text = ast.get_source_segment(src, node) or ast.dump(node)
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and sub.id in named:
                text += '\n' + named[sub.id][0]
        return (line, text)

    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Attribute) and node.func.attr == 'setStyleSheet' \
                and node.args:
            out.append(sheet_at(node.args[0], node.lineno))
            continue
        name = getattr(node.func, 'id', None)
        if not (name or '').startswith('flat_'):
            continue
        if name == 'flat_restyle' and len(node.args) > 1:
            out.append(sheet_at(node.args[1], node.lineno))
        for kw in node.keywords:
            if kw.arg == 'extra':
                out.append(sheet_at(kw.value, node.lineno))
    return out


#: One rule of a stylesheet: `selector { declarations }`, with nothing nested,
#: which is all Qt's subset of CSS can express.
RULE = re.compile(r'([^{}]*)\{([^{}]*)\}')

#: A fill taken from the scheme's selection colour.
HIGHLIGHT_FILL = re.compile(r'background(?:-color)?\s*:\s*palette\(\s*highlight\s*\)')

#: An ink stated in the same rule, whatever it is. Not required to *be*
#: `highlighted-text`: a rule may have a reason for another colour, and this is
#: asking that the question was answered rather than dictating the answer.
RULE_INK = re.compile(r'(?<!-)\bcolor\s*:')

#: Rules that fill with the highlight and state no ink, each because the ink is
#: not theirs to state. Matched on the selector, per app, the way OUTLINE_EXEMPT
#: in check-flat.py is -- a list with reasons rather than a silent skip.
HIGHLIGHT_EXEMPT = (
    ('collectionofapps', '#approw',
     'the selected app row: its banner is artwork and its caption and badge each '
     'carry an opaque background of their own, so nothing is drawn on this fill'),
    ('movie', 'QSplitter::handle:hover',
     'a splitter handle has no text on it'),
    ('digitalartist', 'QSlider::handle:horizontal',
     'a slider handle has no text on it'),
)


def unbrace(text):
    """A sheet read back out of f-string source, with its braces as Qt sees them.

    `sheets()` hands back the source segment where the sheet is not a plain
    constant, so an f-string arrives with its CSS braces doubled and its
    substitutions still in single ones -- `handle{{background:{flat_tone(-1)}}}`.
    Rule-splitting on that finds nothing it can read. So the doubled pair is
    parked, what is left in single braces is a substitution and goes, and the
    pair comes back as the one brace it meant.

    A doubled brace is what says this is f-string source at all, and a segment
    without one is left alone -- its single braces are the sheet's own. Stripping
    them regardless deletes whole rules: the launcher's selected row is
    `'#approw{background:palette(highlight);}' if on else ...`, a plain string in
    a conditional, and treating its one rule as a substitution made it vanish
    from this check rather than fail it.
    """
    if '{{' not in text:
        return text
    text = text.replace('{{', '\x01').replace('}}', '\x02')
    text = re.sub(r'\{[^{}]*\}', '', text)
    return text.replace('\x01', '{').replace('\x02', '}')


def dark_on_dark(path, app):
    """Rules that fill with `palette(highlight)` and leave the ink unsaid.

    JAN-743, the third of Jan's three light-mode faults: *"3 icons everywhere are
    blocks ✗ ie selected highlight dark over dark icon"*, and *"most of
    highlighted icons text should be light. It works here on icon bar
    (horizontal) but not elsewhere"*. The icon bar he says works is
    `flat_toolbar`, whose checked rule states
    `background:palette(highlight);color:palette(highlighted-text)` -- the fill
    and the ink together. The scheme designs those two as a pair; taking the fill
    without the ink leaves whatever `window-text` happens to be on it, which on
    his Light override is #1c181e on a #595992 fill at 2.80:1 -- measured, and
    unreadable.

    So a rule that takes the fill has to say something about the ink. It is not
    told *what* to say: `HIGHLIGHT_EXEMPT` carries the three rules in the suite
    that genuinely have no ink to state, each with the reason.

    This cannot see a fill resolved into an f-string -- the kit's own menu sheet
    is one, because a `palette()` reference there would resolve against the
    palette `darkly` put on the bar (JAN-218). Those go through `--live`, which
    measures pixels instead of reading source.
    """
    bad = []
    exempt = {sel for a, sel, _ in HIGHLIGHT_EXEMPT if a == app}
    for line, text in sheets(path):
        if text is None:
            continue
        for m in RULE.finditer(unbrace(text)):
            selector, body = m.group(1).strip(), m.group(2)
            if not HIGHLIGHT_FILL.search(body) or RULE_INK.search(body):
                continue
            if any(sel in selector for sel in exempt):
                continue
            bad.append((line, ' '.join(selector.split())[:60]))
    return bad


def offences(path):
    bad = []
    for line, text in sheets(path):
        if text is None:
            continue
        if SWATCH.search(text):
            continue
        if any(token in text for token, _ in ALLOWED):
            continue
        for m in COLOUR.finditer(text):
            bad.append((line, m.group(0), ' '.join(text.split())[:90]))
    return bad


def source(app):
    return os.path.join(APPS_DIR, app, f'{app}.py')


def kit_block(text):
    """The app's copy of the kit, or None if it has not been stamped in."""
    if BEGIN not in text or END not in text:
        return None
    return text.split(BEGIN, 1)[1].split(END, 1)[0].strip('\n') + '\n'


def calls(text, name):
    """How many times the app calls `name()`. A mention in a comment is not one."""
    return sum(1 for n in ast.walk(ast.parse(text))
               if isinstance(n, ast.Call) and getattr(n.func, 'id', None) == name)


#: The probe for --live. Resolves the kit against a fixture rather than against
#: whatever the machine running the check happens to be wearing, and does it in
#: a subprocess because a QApplication is a once-per-process thing.
#:
#: Offscreen is fine *here* and nowhere else: these assertions are about what
#: the resolver computes from a file on disk, which is exactly the part that
#: does not need a compositor. The thing offscreen cannot do -- see the desktop
#: at all -- is why JAN-206's own verification was done under wayland.
PROBE = r'''
import importlib.util, json, os, re, shutil, sys, tempfile, time
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['JUSTA_THEME'] = 'auto'
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QPalette

app_py, dark_fx, light_fx = sys.argv[1], sys.argv[2], sys.argv[3]
work = tempfile.mkdtemp(prefix='check-theme-')
live = os.path.join(work, 'scheme.json')
os.environ['JUSTA_SCHEME_FILE'] = live
# Nothing in this process may read the real home: an override that stopped
# working would otherwise be masked by the checking machine's own scheme.
os.environ['XDG_STATE_HOME'] = os.path.join(work, 'state')
os.environ['XDG_CONFIG_HOME'] = os.path.join(work, 'config')

def install(fixture):
    """Replace the live scheme the way matugen does: temp file, then rename."""
    tmp = live + '.new'
    shutil.copyfile(fixture, tmp)
    os.replace(tmp, live)

install(dark_fx)
app = QApplication(['check-theme'])
spec = importlib.util.spec_from_file_location('appmod', app_py)
mod = importlib.util.module_from_spec(spec); sys.modules['appmod'] = mod
spec.loader.exec_module(mod)

# The suite's shared mode file, redirected -- the one path above that still went
# to the real home, because it is expanduser'd at import rather than read from
# the environment at each call the way the scheme file is. Rebinding the module
# global is enough: theme_mode, theme_saved_mode, theme_save_mode and
# _ThemeFollower._rewatch all go through it. Two things turn on this. Case 8
# writes it, so it has to be a file this probe owns; and case 6 *already* wrote
# it by triggering the Dark menu item, so until now running the check reset
# whatever mode Jan had actually chosen. Its own directory, not `work`, so that
# the scheme file's directory watch cannot stand in for the one case 8 is about.
share = os.path.join(work, 'share', 'justapps')
os.makedirs(share)
mod.THEME_SETTINGS = os.path.join(share, 'theme.json')

dark = json.load(open(dark_fx))['colours']
light = json.load(open(light_fx))['colours']
def hexof(d, role):
    v = d[role]
    return v if v.startswith('#') else '#' + v

def desk_of(pal):
    """The desk this palette resolves, without installing it application-wide.

    `flat_desk_colour` reads a widget's own palette when it is given one, which
    is what lets a dialog have its own desk -- and here it is what lets a probe
    ask "what desk would this palette get?" without disturbing the one the rest
    of the file is measuring.
    """
    from PySide6.QtWidgets import QWidget
    w = QWidget(); w.setPalette(pal)
    return mod.flat_desk_colour(w)

def assert_desk(pal, what):
    """The desk off `pal` is clear of the window it sits in and of the page it
    holds. JAN-217: the second half is the one nothing used to check, and it is
    the one that was broken -- on exactly these resolved palettes."""
    win = pal.color(QPalette.Window)
    desk = desk_of(pal)
    assert mod.flat_dl(desk, win) >= mod.FLAT_TONE_MIN_DL, (
        f'{what}: the desk is {desk.name()} on a Window of {win.name()}, dL* '
        f'{mod.flat_dl(desk, win):.2f} -- under {mod.FLAT_TONE_MIN_DL}, so the '
        f'stage and the panel beside it are one field')
    assert mod.flat_dl(desk, mod.FLAT_PAPER) >= mod.FLAT_DESK_MIN_DL, (
        f'{what}: the desk is {desk.name()} and the paper on it {mod.FLAT_PAPER}, '
        f'dL* {mod.flat_dl(desk, mod.FLAT_PAPER):.2f} -- under '
        f'{mod.FLAT_DESK_MIN_DL}, so the page has no edge')

# 1. A dark scheme on disk yields a dark palette, with its own colours in it.
pal, polarity, src = mod.theme_resolve('auto')
assert polarity == 'dark', f'dark scheme.json resolved {polarity} ({src})'
assert src == 'scheme.json', f'dark scheme.json was not the source: {src}'
for role, want in (('Window', hexof(dark, 'surfaceContainer')),
                   ('WindowText', hexof(dark, 'onSurface')),
                   ('Base', hexof(dark, 'surfaceContainerHigh')),
                   ('Highlight', hexof(dark, 'primary')),
                   ('HighlightedText', hexof(dark, 'onPrimary'))):
    got = pal.color(getattr(QPalette, role)).name()
    assert got == want, f'{role} is {got}, scheme.json says {want}'

# 1a. JAN-208, stated as the property rather than as a role name: whatever Window
#     resolves to, the desk must be able to separate itself from it. This is
#     exactly what `background -> Window` failed -- mocha's `background` is pure
#     #000000, so flat_step(-1) clamped and handed the base straight back. It is
#     asserted here, against the real scheme on disk, as well as in check-flat.py,
#     because this is the half that can be broken by editing THEME_ROLES.
#
#     Via `flat_desk_colour` rather than `flat_step(win, -1)`, and that is
#     JAN-217: a bare -1 step is no longer what any desk is painted with, so
#     asserting on it would have let a THEME_ROLES edit break the real desk while
#     this line went on passing. The paper floor is checked here too -- the
#     mapping is only correct if the surface it feeds can hold a page edge.
assert_desk(pal, "Jan's own scheme")

# 2. A light scheme yields a light one. Same code, no name anywhere in it.
install(light_fx)
pal, polarity, src = mod.theme_resolve('auto')
assert polarity == 'light', f'light scheme.json resolved {polarity} ({src})'
assert pal.color(QPalette.Window).name() == hexof(light, 'surfaceContainer')
assert pal.color(QPalette.Window).lightnessF() > 0.5, 'light window is not light'
assert pal.color(QPalette.WindowText).lightnessF() < 0.5, 'light text is not dark'
assert_desk(pal, 'the light fixture')

# 2a. And the fallback chain holds when a scheme simply has not got
#     `surfaceContainer`. It must step along to the next container role rather
#     than drop to `background`, which is where the desk rung dies.
thin = dict(light)
del thin['surfaceContainer']
json.dump({'mode': 'light', 'colours': thin}, open(live + '.thin', 'w'))
os.replace(live + '.thin', live)
pal, polarity, src = mod.theme_resolve('auto')
assert polarity == 'light', f'surfaceContainer-less scheme resolved {polarity}'
win = pal.color(QPalette.Window).name()
assert win == hexof(light, 'surfaceContainerLow'), \
    f'with no surfaceContainer, Window fell to {win} instead of surfaceContainerLow'
assert win != hexof(light, 'background'), 'the fallback chain landed on `background`'
assert_desk(pal, 'the light fixture with no surfaceContainer')

# 3. The override overrides, both ways, and keeps its contrast pairs apart.
for fixture, mode in ((light_fx, 'dark'), (dark_fx, 'light')):
    install(fixture)
    pal, polarity, src = mod.theme_resolve(mode)
    assert polarity == mode, f'{mode} override on {os.path.basename(fixture)} gave {polarity}'
    win = pal.color(QPalette.Window)
    assert mod.theme_polarity(win) == mode, f'{mode} override window is {win.name()}'
    hi, hit = pal.color(QPalette.Highlight), pal.color(QPalette.HighlightedText)
    assert abs(hi.lightnessF() - hit.lightnessF()) > 0.2, 'override flattened the highlight'
    txt = pal.color(QPalette.WindowText)
    assert abs(win.lightnessF() - txt.lightnessF()) > 0.4, 'override flattened the text'
    # and the override's palette can still hold a page edge. This is the arm
    # JAN-217 was reported on: mirroring mocha puts Window 13/255 off white, and
    # the desk used to clamp onto the paper and leave the page with no edge.
    assert_desk(pal, f'the {mode} override on {os.path.basename(fixture)}')

# 3a. And the override's *accent* is the scheme's, not a mirror of it (JAN-743).
#     Case 3 above asked only that the highlight pair stay apart in lightness,
#     and the fault it missed satisfied that comfortably: mirroring mocha's
#     #c2c1ff gave #00003e, L* 3.1, a near-black fill with a light ink on it --
#     apart, and the dark blue Jan reported. So this asks the two questions case
#     3 could not: where the fill came from, and whether anything can be read on
#     it. 4.5 is WCAG AA for body text; the four arms measure 6.3 and up.
MIN_ACCENT_CONTRAST = 4.5
for fixture, mode in ((light_fx, 'dark'), (dark_fx, 'light')):
    install(fixture)
    want = mod.theme_read_scheme(fixture)['colours'].get('inversePrimary')
    pal, _, _ = mod.theme_resolve(mode)
    hi = pal.color(QPalette.Highlight)
    assert hi.name() == QColor(want).name(), \
        (f'the {mode} override highlight is {hi.name()}, not the scheme\'s own '
         f'inversePrimary {QColor(want).name()} -- JAN-743')
    ink = pal.color(QPalette.HighlightedText)
    got = mod.theme_contrast(ink, hi)
    assert got >= MIN_ACCENT_CONTRAST, \
        (f'{ink.name()} on {hi.name()} is {got:.2f}:1 in the {mode} override -- '
         f'a selection nothing can be read on')

# 4. 'auto' with no scheme file anywhere does not crash and does not invent one.
os.remove(live)
pal, polarity, src = mod.theme_resolve('auto')
assert polarity in ('dark', 'light'), f'no scheme at all gave {polarity}'

# 5. The watcher: an already-running app repaints when the file is replaced.
#    This is the bit a path-only QFileSystemWatcher gets wrong -- it would see
#    the first rename and nothing after it.
install(dark_fx)
follower = mod.theme_follow_desktop(app)
assert follower is not None, 'theme_follow_desktop returned nothing'
assert mod.theme_follow_desktop(app) is follower, 'theme_follow_desktop is not idempotent'
assert app.palette().color(QPalette.Window).name() == hexof(dark, 'surfaceContainer'), \
    'theme_follow_desktop did not apply the dark scheme'

def settle(want, what):
    end = time.time() + 5
    while time.time() < end:
        app.processEvents()
        if app.palette().color(QPalette.Window).name() == want:
            return
        time.sleep(0.02)
    raise AssertionError(f'{what}: window stayed {app.palette().color(QPalette.Window).name()}, '
                         f'wanted {want}')

# 5a. A sheet that only *names* a role has to follow too. Qt resolves
#     palette(mid) when the sheet is parsed and then keeps the colour, which is
#     how GRAPHICartist's canvas desk stayed on the dark scheme's outline colour
#     with a light window behind it.
from PySide6.QtWidgets import QScrollArea
desk = QScrollArea()
desk.setStyleSheet('QScrollArea{background:palette(mid);border:none}')
desk.resize(40, 30)
desk.show()
app.processEvents()
def desk_colour():
    from PySide6.QtGui import QImage
    im = QImage(40, 30, QImage.Format_RGB32); im.fill(0); desk.render(im)
    return im.pixelColor(20, 15).name()
assert desk_colour() == hexof(dark, 'outlineVariant'), \
    f'palette(mid) resolved to {desk_colour()}, not the scheme outline'

install(light_fx)
settle(hexof(light, 'surfaceContainer'), 'first scheme change')
app.processEvents()
assert desk_colour() == hexof(light, 'outlineVariant'), \
    f'palette(mid) in a stylesheet stayed {desk_colour()} after the scheme changed'
install(dark_fx)
settle(hexof(dark, 'surfaceContainer'), 'second scheme change (the rename a path watch misses)')
install(light_fx)
settle(hexof(light, 'surfaceContainer'), 'third scheme change')

# 5b. JAN-751: the surfaces the *kit* paints have to follow on the **first**
#     switch, not the one after it. Case 5a covers a sheet that only names a
#     role, and `theme_repolish` re-parses those. These are the ones it cannot
#     reach that way: a kit surface resolves its tone to a literal, and the
#     sheet carrying that literal is what pins the widget's palette, so the
#     widget's resolved palette never moves and Qt sends it no palette event at
#     all -- a styled QTabBar heard zero events across an app.setPalette() where
#     a plain QLabel beside it heard PaletteChange. Its `_FlatRestyler` is
#     therefore mute and `theme_repolish` has to drive the restyle itself.
#
#     Jan reported both halves of that on 18 December: the tab bar boxes keeping
#     the old colour and then taking it up on the next switch, and a desk that
#     never moved at all -- `flat_desk` reads `w.palette()`, which its own last
#     sheet had pinned, so it recomputed the previous desk for ever.
#
#     Nothing is processed between `settle` returning and the assertions, which
#     is the "same event loop turn" half: settle stops on the turn the palette
#     moved, so anything still stale here is a switch behind.
from PySide6.QtWidgets import QMainWindow, QDockWidget, QLabel, QTabBar
from PySide6.QtCore import Qt
kitwin = QMainWindow()
dock_a = QDockWidget('Swatches', kitwin); dock_a.setWidget(QLabel('a'))
dock_b = QDockWidget('Layers', kitwin); dock_b.setWidget(QLabel('b'))
kitwin.addDockWidget(Qt.RightDockWidgetArea, dock_a)
kitwin.addDockWidget(Qt.RightDockWidgetArea, dock_b)
kitwin.tabifyDockWidget(dock_a, dock_b)
stage = QScrollArea()
kitwin.setCentralWidget(stage)
kitwin.resize(400, 300)
kitwin.show()
app.processEvents()
tabbars = kitwin.findChildren(QTabBar)
assert tabbars, 'no tabified dock tab bar to measure the switch on'
tabbar = tabbars[0]
mod.flat_tabs(tabbar)
mod.flat_desk(stage)

def kit_wants():
    """The tab-bar fill and the desk the kit resolves off the palette in force."""
    return (mod.flat_tone(0), mod.flat_desk_colour(None).name())

def kit_wears():
    """What those two surfaces are actually wearing, read out of their sheets."""
    fill = re.search(r'QTabBar\{background:(#[0-9a-f]{6})', tabbar.styleSheet())
    desk = re.search(r'background:(#[0-9a-f]{6})', stage.styleSheet())
    assert fill and desk, (f'the kit sheets are unreadable: tab bar '
                           f'{tabbar.styleSheet()!r}, desk {stage.styleSheet()!r}')
    return (fill.group(1), desk.group(1))

assert kit_wears() == kit_wants(), \
    f'the kit surfaces came up wearing {kit_wears()}, not {kit_wants()}'
for fixture, which, nth in ((dark_fx, dark, 'first'), (light_fx, light, 'second'),
                            (dark_fx, dark, 'third')):
    was = kit_wears()
    install(fixture)
    settle(hexof(which, 'surfaceContainer'), f'{nth} kit switch')
    assert kit_wears() == kit_wants(), (
        f'the {nth} switch left the tab bar and the desk wearing {kit_wears()} '
        f'(they were {was}) where the kit now resolves {kit_wants()} -- a switch '
        f'behind, which is JAN-751')

# 6. The menu is three modes, exclusive, with Follow desktop ticked by default.
menu = mod.theme_menu()
acts = menu.actions()
assert [a.text() for a in acts] == [mod.THEME_LABELS[m] for m in mod.THEME_MODES], \
    f'menu reads {[a.text() for a in acts]}'
assert all(a.isCheckable() for a in acts), 'a theme choice is not checkable'
assert [a.isChecked() for a in acts] == [True, False, False], \
    'Follow desktop is not the default tick'
acts[2].trigger()
assert follower.mode() == 'dark', f'picking Dark left the mode at {follower.mode()}'
follower.set_mode('auto')

# 7. The other direction, which nothing above covers. Case 5 is a scheme picked
#    in *this* process; this is a scheme picked in another application -- the
#    Qt-built GRAPHICartist, or any of the other six -- which reaches this one
#    only through the shared mode file. JAN-310: that file used to be read once,
#    at construction, so a scheme chosen next door arrived at the next launch
#    and not before it.
#
#    Written by rename throughout, because that is how GRAPHICartist writes it
#    (QSaveFile), which is the case a path-only watch gets wrong.
#
#    Before case 8 and not after it, because this is the only case past case 5
#    that pumps the event loop, and the window case 8 builds queues a
#    singleShot(0, after_show) in its constructor. after_show opens the file
#    named on the command line -- which here is the app's own source, since the
#    probe's argv is where the paths come from -- and puts a modal "it isn't a
#    site file" box over it that nothing is ever going to click.
def share_mode(mode):
    tmp = mod.THEME_SETTINGS + '.new'
    with open(tmp, 'w') as fh:
        json.dump({'mode': mode}, fh)
    os.replace(tmp, mod.THEME_SETTINGS)

def quiet(seconds):
    """Pump long enough for the 120ms settle to fire, and for what it does next."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)

def settle_until(cond, what):
    end = time.time() + 5
    while time.time() < end:
        app.processEvents()
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError(what)

install(dark_fx)
follower.set_mode('auto')
follower.apply()
assert follower.mode() == 'auto', f'case 7 starts at {follower.mode()}, not auto'

# 7a. While JUSTA_THEME pins the run -- this probe sets it -- the shared file
#     does not get to overturn it. The file says light and the scheme on disk is
#     dark, so a leak would be visible in the window as well as in the mode.
share_mode('light')
quiet(0.6)
assert follower.mode() == 'auto', \
    f'the shared file overturned a pinned JUSTA_THEME: mode is {follower.mode()}'
got = app.palette().color(QPalette.Window).name()
assert got == hexof(dark, 'surfaceContainer'), \
    f'a pinned run followed the shared file into {got}'

# 7b. Unpinned, the same write lands, and within a frame rather than at the next
#     launch. Asserted on polarity, not on a fixture colour: `light` over a dark
#     scheme is that scheme mirrored, which is nothing in either fixture.
del os.environ['JUSTA_THEME']
share_mode('light')
settle_until(lambda: follower.mode() == 'light',
             'a `light` written into the shared mode file never reached the running '
             f'follower: mode stayed {follower.mode()}')
bg = app.palette().color(QPalette.Window)
assert mod.theme_polarity(bg) == 'light', \
    f'the follower took the shared mode but stayed {mod.theme_polarity(bg)} ({bg.name()})'

# and again, which is the half a path-only watch fails: the first rename
# replaced the inode it had just started watching.
share_mode('dark')
settle_until(lambda: follower.mode() == 'dark',
             'a second write to the shared mode file went unseen -- the path watch '
             'went deaf after the first rename')
bg = app.palette().color(QPalette.Window)
assert mod.theme_polarity(bg) == 'dark', f'second shared write left the window {bg.name()}'

# and the Appearance menu from case 6 agrees the next time it is opened. The
# tick used to be set once, at build time, which was honest while the mode could
# only be changed from this process -- now it can be changed from the next
# window along, and a menu still reading Follow desktop over a window that is
# not following anything is a worse lie than the one JAN-310 fixed.
#
# Cleared first rather than trusting whatever case 6 left ticked: with three
# modes and the menu last touched by hand, a stale tick lands on the mode in
# force often enough that this assertion passed against a build-time-only tick
# when it sat two writes further down.
for act in menu.actions():
    act.setChecked(False)
menu.aboutToShow.emit()
ticks = [a.isChecked() for a in menu.actions()]
assert ticks == [m == follower.mode() for m in mod.THEME_MODES], \
    f'the Appearance menu reads {ticks} with the mode at {follower.mode()}'

# 7c. And a file saying nothing recognisable leaves the mode where it is, which
#     is the Qt side's "null is not a scheme". A write caught mid-flight is the
#     realistic case, and dragging an open window to auto on the strength of one
#     is worse than ignoring it.
share_mode('light')
settle_until(lambda: follower.mode() == 'light', 'the mode did not return to light')
tmp = mod.THEME_SETTINGS + '.new'
with open(tmp, 'w') as fh:
    fh.write('{"mode": "dar')
os.replace(tmp, mod.THEME_SETTINGS)
quiet(0.6)
assert follower.mode() == 'light', \
    f'a half-written theme.json moved the mode to {follower.mode()}'
bg = app.palette().color(QPalette.Window)
assert mod.theme_polarity(bg) == 'light', \
    f'a half-written theme.json repainted the window {bg.name()}'

# and back to how case 8 expects to find things: pinned and following the
# desktop, which is how the probe started. Leaving `light` behind would make
# case 8's "defaults to Follow desktop" assertion a test of case 7's leftovers.
os.environ['JUSTA_THEME'] = 'auto'
follower.set_mode('auto')
assert follower.mode() == 'auto', f'case 7 ended at {follower.mode()}, not auto'

# 8. And the app's real window carries it. theme_menu() working in isolation is
#    not the same as it being reachable: the menu has to be built into whatever
#    this app calls its main window, which for the launcher is a '?' popup and
#    for the other six is a menu bar.
install(dark_fx)
follower.apply()
from PySide6.QtWidgets import QMainWindow, QMenu
win = None
for name in ('Main', 'MainWindow', 'Launcher'):
    cls = getattr(mod, name, None)
    if isinstance(cls, type) and issubclass(cls, QMainWindow):
        win = cls(); break
assert win is not None, 'no QMainWindow subclass called Main/MainWindow/Launcher'
found = [m for m in win.findChildren(QMenu) if m.title().replace('&', '') == 'Appearance']
assert found, 'the built window has no Appearance menu anywhere in it'
# Built is not the same as reachable: theme_menu() parents the QMenu to whatever
# it was handed, so a menu that was created and then never addMenu()'d is still
# a child of the window and still turns up in findChildren.
#
# There are two legitimate ways to reach one since JAN-737: added to a menu or a
# menu bar, or hung off a button. So reachability is asked of every Appearance
# menu in the window and not just of the first one findChildren happens to
# return -- with the corner button in, the first one is the button's.
from PySide6.QtWidgets import QMenuBar, QToolButton
hosts = win.findChildren(QMenu) + win.findChildren(QMenuBar)
buttons = win.findChildren(QToolButton)
def reachable(menu):
    if any(menu.menuAction() in h.actions() for h in hosts):
        return True
    return any(b.menu() is menu for b in buttons)
reached = [m for m in found if reachable(m)]
assert reached, 'the Appearance menu exists but is nothing in the window opens it'
for menu in reached:
    labels = [a.text() for a in menu.actions()]
    assert labels == [mod.THEME_LABELS[m] for m in mod.THEME_MODES], \
        f'in-window menu reads {labels}'
    assert [a.isChecked() for a in menu.actions()] == [True, False, False], \
        'in-window menu does not default to Follow desktop'

# 9. And JAN-737 proper: the control is on the face of the window, not only
#    inside a pulldown. Jan asked for this because in six of the seven apps he
#    could not find the submenu at all.
bar = win.menuBar() if win.findChildren(QMenuBar) else None
if bar is not None:
    corner = bar.cornerWidget(mod._TQt.TopRightCorner)
    assert isinstance(corner, QToolButton), \
        f'nothing on the right-hand end of the menu bar, found {corner!r}'
else:
    # The launcher has no menu bar; its button is placed over the banner. Its
    # '?' is not a candidate -- that one's menu is Help, not Appearance.
    corner = next((b for b in buttons if b.menu() in reached), None)
    assert corner is not None, 'no appearance button on the launcher banner'
assert corner.menu() in reached, 'the corner control does not open the Appearance menu'
# It has to say which mode is on, or it is decoration.
assert corner.text() == mod.THEME_GLYPHS['auto'], \
    f'corner control reads {corner.text()!r} while the mode is auto'
for mode in ('light', 'dark'):
    follower.set_mode(mode)
    corner.menu().aboutToShow.emit()
    assert corner.text() == mod.THEME_GLYPHS[mode], \
        f'mode is {mode} but the corner control still reads {corner.text()!r}'
follower.set_mode('auto')
corner.menu().aboutToShow.emit()
assert corner.text() == mod.THEME_GLYPHS['auto'], \
    f'back on auto but the corner control reads {corner.text()!r}'

shutil.rmtree(work, ignore_errors=True)
'''


def live(app):
    """Import the app and resolve its kit against the two fixtures."""
    dark = os.path.join(FIXTURES, 'scheme-dark.json')
    light = os.path.join(FIXTURES, 'scheme-light.json')
    for f in (dark, light):
        if not os.path.isfile(f):
            return [f'fixture missing: {os.path.relpath(f, REPO)}']
    r = subprocess.run([sys.executable, '-c', PROBE, source(app), dark, light],
                       capture_output=True, text=True, timeout=300)
    if r.returncode == 0:
        return []
    last = [ln for ln in r.stderr.strip().splitlines() if ln.strip()]
    return [f'{app}: the theme kit does not resolve -- {last[-1] if last else "no output"}']


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--write', action='store_true',
                    help='stamp KIT into every app (after the VERSION line)')
    ap.add_argument('--live', action='store_true',
                    help='also resolve each app\'s kit against the fixtures (needs PySide6)')
    args = ap.parse_args()

    if args.write:
        return write()

    faults = []

    # 1. No colour literals in chrome.
    files = []
    for app in sorted(os.listdir(APPS_DIR)):
        d = os.path.join(APPS_DIR, app)
        if not os.path.isdir(d):
            continue
        files += [os.path.join(d, f) for f in sorted(os.listdir(d))
                  if f.endswith('.py') and not f.startswith('test_')]
    for f in files:
        rel = os.path.relpath(f, REPO)
        bad = offences(f)
        if bad:
            faults.append(f'{rel}: {len(bad)} hardcoded colour(s) in chrome')
            for line, colour, context in bad:
                faults.append(f'  {rel}:{line}: {colour}   {context}')

    # 1a. And no selection fill with the ink left unsaid (JAN-743).
    for f in files:
        rel = os.path.relpath(f, REPO)
        app = os.path.basename(os.path.dirname(f))
        for line, selector in dark_on_dark(f, app):
            faults.append(f'  {rel}:{line}: `{selector}` fills with '
                          f'palette(highlight) and states no colour -- the ink '
                          f'left on it is window-text, which is dark over dark '
                          f'in the polarity the scheme did not design the fill '
                          f'for (JAN-743). Say color:palette(highlighted-text), '
                          f'or add it to HIGHLIGHT_EXEMPT with the reason.')

    # 2. Something fills the palette, in every app, from one source of truth.
    for app in APPS:
        path = source(app)
        if not os.path.isfile(path):
            faults.append(f'{app}: {os.path.relpath(path, REPO)} is missing')
            continue
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        block = kit_block(text)
        if block is None:
            faults.append(f'{app}: no desktop theme kit -- run tools/check-theme.py --write')
        elif block != KIT:
            faults.append(f'{app}: its copy of the desktop theme kit has drifted from '
                          f'tools/check-theme.py -- run --write')
        if not calls(text, 'theme_follow_desktop'):
            faults.append(f'{app}: never calls theme_follow_desktop() -- its palette '
                          f'is whatever Qt guessed, which under Hyprland is grey')
        if not calls(text, 'theme_menu'):
            faults.append(f'{app}: no theme_menu() -- the Light/Dark override has '
                          f'nowhere to be chosen from')
        # A submenu is not enough on its own. Jan asked for the control to be on
        # the menu bar itself (JAN-737) precisely because he could not find the
        # submenu in six of the seven apps. Counted against the app's own code
        # with its copy of the kit cut out, because the kit installs the button
        # for itself and would otherwise satisfy this rule on every app for free.
        body = text.replace(block, '') if block else text
        if 'self.menuBar()' in text:
            want, how = 'theme_corner_button', 'on the right end of its menu bar'
        else:
            # The launcher is frameless and has no QMenuBar, so it builds the
            # button and places it beside its '?' itself.
            want, how = 'theme_button', 'beside its window buttons'
        if not calls(body, want):
            faults.append(f'{app}: no {want}() -- the appearance control is not '
                          f'{how}, so it is back to being hidden in a pulldown, '
                          f'which is what JAN-737 asked us to stop doing')

    if args.live:
        try:
            import PySide6                                        # noqa: F401
        except ImportError:
            print('note: PySide6 is not installed here, so --live was skipped')
        else:
            for app in APPS:
                faults += live(app)

    if faults:
        print(f'{len(faults)} fault(s):', file=sys.stderr)
        for f in faults:
            print(f'  {f}' if not f.startswith('  ') else f, file=sys.stderr)
        print('\nChrome takes its colours from the desktop: use palette(window),'
              '\npalette(base), palette(text), palette(mid), palette(highlight)…'
              '\nIf this really is paper, a letterbox, a signal or a swatch, say so'
              '\nin ALLOWED at the top of this file and give the reason.'
              '\nThe palette itself comes from the desktop theme kit (KIT here,'
              '\nstamped by --write); JAN-206 is why it is not Qt\'s job.', file=sys.stderr)
        return 1
    print(f'theme: OK — {len(files)} app sources, every chrome colour comes from the '
          f'palette, and {len(APPS)} apps fill that palette from the desktop')
    return 0


def write():
    """Stamp KIT into every app, after its VERSION line or over the old copy."""
    for app in APPS:
        path = source(app)
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        new = f'{BEGIN}\n{KIT}{END}\n'
        if BEGIN in text and END in text:
            head, rest = text.split(BEGIN, 1)
            tail = rest.split(END, 1)[1].lstrip('\n')
            out = head + new + '\n' + tail
        else:
            lines = text.splitlines(keepends=True)
            at = next((i for i, ln in enumerate(lines) if ln.startswith('VERSION')), None)
            if at is None:
                print(f'{app}: no VERSION line to stamp the kit after', file=sys.stderr)
                return 1
            out = ''.join(lines[:at + 1]) + '\n\n' + new + ''.join(lines[at + 1:])
        if out != text:
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(out)
            print(f'{app}: theme kit written')
        else:
            print(f'{app}: theme kit already current')
    return 0


if __name__ == '__main__':
    sys.exit(main())
