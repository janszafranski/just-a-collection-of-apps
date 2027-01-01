#!/usr/bin/env python3
"""Build DIGITALartist's illustrated docs — a User Guide and a Quick Start — from the
running app, matching the look of the other CREATORsuite manuals.

    python3 tools/build-digitalmanual.py            # both docs (HTML)
    python3 tools/build-digitalmanual.py --quick    # just the Quick Start

DIGITALartist was the one app of the seven that shipped no guides at all, so it had
no Help ▸ User Guide / Quick Start either and `tools/check-guide-viewer.py` had
nothing to check in it (JAN-744). This is the generator that gives it the documents;
the Help entries open them through the suite's shared `open_guide()`.

**Every picture in here is painted by the app's own engine.** The demos are not
drawn by this file: it builds the real `Main` window offscreen, points it at a
fresh `Document`, and drives `Canvas._stamp()` — the same dab-interpolation loop
a mouse drag goes through — then composites. So a change to the pencil's tooth
gate or to the oil's wet-on-wet mixing shows up in the next build of the guide,
and a stroke the guide shows is a stroke the program really makes. The same
reason the other five generators read their transition and effect tables out of
the app rather than typing them: a manual that can drift from the code does.

The window is built once, under a timeout guard. If that construction hangs or
raises, the guide degrades to text and the parts that need no window, and says
so — it never blocks on a capture.

Images embed as data URIs, so each HTML file is self-contained. The PDFs come
afterwards from `tools/make_pdfs.py digitalartist`.
"""
from __future__ import annotations
import argparse, base64, html as H, importlib.util, io, math, os, signal, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "apps" / "digitalartist" / "digitalartist.py"
OUT = ROOT / "apps" / "digitalartist"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# The shortcut chapter every guide now carries (JAN-740). Beside this file, so the
# import works wherever the generator is run from.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import guide_shortcuts                                             # noqa: E402
_REAL_ARGS = sys.argv[1:]
sys.argv = ["build-digitalmanual"]

from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog,             # noqa: E402
                               QInputDialog, QMessageBox)
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QFont        # noqa: E402
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt                         # noqa: E402

app = QApplication.instance() or QApplication([])

# Silence modal boxes and file pickers so a driver call never blocks.
for _n in ("information", "warning", "critical", "question", "about"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: 0))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
QInputDialog.getInt = staticmethod(lambda *a, **k: (0, False))
QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))

# Capture every QDialog the app opens offscreen, then dismiss it so nothing is applied.
DGRABS: dict = {}


def _cap_exec(self, *a, **k):
    try:
        self.setAttribute(Qt.WA_DontShowOnScreen, True)
        if self.size().width() < 80 or self.size().height() < 60:
            self.adjustSize()
        self.show()
        for _ in range(14):
            app.processEvents()
        key = self.windowTitle() or ("dialog%d" % len(DGRABS))
        DGRABS[key] = _grab(self)
        self.hide()
    except Exception:
        pass
    return 0


QDialog.exec = _cap_exec


def _load():
    spec = importlib.util.spec_from_file_location("digitalartist", APP)
    m = importlib.util.module_from_spec(spec)
    sys.modules["digitalartist"] = m
    spec.loader.exec_module(m)
    return m


DA = _load()

try:
    from PIL import Image
except Exception:
    Image = None

_TMP = ROOT / "tools" / "_tmp_dgrab.png"


def _grab(widget) -> "Image.Image":
    widget.grab().save(str(_TMP), "PNG")
    return Image.open(str(_TMP)).convert("RGB").copy()


def _pil(qimg) -> "Image.Image":
    qimg.save(str(_TMP), "PNG")
    return Image.open(str(_TMP)).convert("RGB").copy()


# ------------------------------------------------------------------- timeout guard
class _Timeout(Exception):
    pass


def _with_timeout(secs, fn):
    """Run fn() but abort with None if it takes longer than `secs` (SIGALRM, POSIX)."""
    if not hasattr(signal, "SIGALRM"):
        try:
            return fn()
        except Exception as e:
            print("capture failed:", e)
            return None

    def _alarm(_sig, _frm):
        raise _Timeout()

    old = signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(int(secs))
    try:
        return fn()
    except _Timeout:
        print("capture timed out after", secs, "s — skipping")
        return None
    except Exception as e:
        print("capture failed:", e)
        return None
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


# =================================================================== painting demos
# Painted by the app, not by this file: a fresh Document is hung on the real window
# and the real dab loop is driven over it. See the module docstring.
WIN = None                      # the live Main window, or None if it would not build


def _hex(col):
    return tuple(int(col[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def _set_params(params):
    """Put the tool-settings strip where the demo wants it. A checkbox param
    (Insta-Dry, Auto Clean) is checked; everything else is a LabeledSlider."""
    from PySide6.QtWidgets import QCheckBox
    for name, value in (params or {}).items():
        w = WIN._tool_sliders.get(name)
        if w is None:
            print(f"  demo: {WIN.tool} has no {name!r} setting")
            continue
        if isinstance(w, QCheckBox):
            w.setChecked(value > 0.5)
        else:
            w.set_value(value)


def stroke(doc, tool, pts, colour="#1f4e9c", size=28, pressure=0.85, params=None):
    """Paint one stroke through the app's own press / drag / release path."""
    WIN.doc = doc
    WIN.canvas.doc = doc
    WIN.select_tool(tool)
    WIN.size = size
    WIN.pressure = pressure
    WIN.picker.set_rgb(*_hex(colour))
    _set_params(params)
    WIN.canvas._dirty = None
    doc.begin_stroke(auto_clean=WIN.tool_param("Auto Clean", 1.0) > 0.5)
    x0, y0 = pts[0]
    WIN.canvas._stamp(x0, y0, x0, y0)
    for x1, y1 in pts[1:]:
        WIN.canvas._stamp(x0, y0, x1, y1)
        x0, y0 = x1, y1
    WIN.canvas._finish_stroke()


def sheet(w=560, h=330):
    """A fresh painting to demonstrate on, with the app's own canvas grain."""
    return DA.Document(w, h)


def wave(x0, x1, y, amp=26, n=36):
    """A hand-like stroke path — a shallow sine, so a demo stroke is not a ruler line."""
    return [(x0 + (x1 - x0) * i / n, y + amp * math.sin(math.pi * i / n * 1.6))
            for i in range(n + 1)]


def shot(doc):
    return _pil(doc.composite_qimage())


def capture_demos():
    """Every picture the paint engine can make. Needs the window (for the dab loop)
    but no screen."""
    IM = {}
    if WIN is None:
        return IM

    def one(key, build):
        try:
            IM[key] = build()
        except Exception as e:
            print(f"demo {key} failed: {e}")

    # -- the six tools, each painting what it is for -------------------------
    def pencil():
        d = sheet(560, 300)
        for i, press in enumerate((0.25, 0.55, 0.95)):
            stroke(d, "pencil", wave(60, 500, 70 + i * 85, amp=14), "#2b2b33",
                   size=16, pressure=press, params={"Grain": 0.85, "Softness": 0.3})
        return shot(d)

    def oil_wet():
        d = sheet(560, 300)
        # Yellow laid down first, blue dragged through it while it is still wet:
        # the engine carries colour on the brush, so the crossing muddies to green.
        stroke(d, "oil", wave(50, 510, 110, amp=18), "#e8c33a", size=46, pressure=0.95,
               params={"Loading": 0.9, "Thinners": 0.1, "Thickness": 0.6,
                       "Insta-Dry": 0.0, "Auto Clean": 1.0})
        stroke(d, "oil", [(140, 40), (200, 250), (300, 60), (420, 250)], "#1f4e9c",
               size=42, pressure=0.95,
               params={"Loading": 0.85, "Thinners": 0.15, "Thickness": 0.6,
                       "Insta-Dry": 0.0, "Auto Clean": 0.0})
        return shot(d)

    def oil_dry():
        d = sheet(560, 300)
        stroke(d, "oil", wave(50, 510, 110, amp=18), "#e8c33a", size=46, pressure=0.95,
               params={"Loading": 0.9, "Thinners": 0.1, "Thickness": 0.6,
                       "Insta-Dry": 1.0, "Auto Clean": 1.0})
        stroke(d, "oil", [(140, 40), (200, 250), (300, 60), (420, 250)], "#1f4e9c",
               size=42, pressure=0.95,
               params={"Loading": 0.85, "Thinners": 0.15, "Thickness": 0.6,
                       "Insta-Dry": 1.0, "Auto Clean": 1.0})
        return shot(d)

    def watercolour():
        d = sheet(560, 300)
        stroke(d, "watercolour", wave(70, 300, 110, amp=22), "#1f7a8c", size=54,
               pressure=0.8, params={"Thinners": 0.4, "Loading": 0.7,
                                     "Color Bleed": 0.75, "Paper Wet": 1.0,
                                     "Insta-Dry": 0.0})
        stroke(d, "watercolour", wave(250, 500, 180, amp=18), "#b5651d", size=54,
               pressure=0.8, params={"Thinners": 0.5, "Loading": 0.7,
                                     "Color Bleed": 0.75, "Paper Wet": 1.0,
                                     "Insta-Dry": 0.0})
        return shot(d)

    def knife():
        d = sheet(560, 300)
        stroke(d, "oil", wave(50, 510, 100, amp=16), "#c0392b", size=52, pressure=0.95,
               params={"Loading": 0.9, "Thinners": 0.05, "Thickness": 0.8,
                       "Insta-Dry": 0.0, "Auto Clean": 1.0})
        stroke(d, "oil", wave(50, 510, 200, amp=16), "#ecf0f1", size=52, pressure=0.95,
               params={"Loading": 0.9, "Thinners": 0.05, "Thickness": 0.8,
                       "Insta-Dry": 0.0, "Auto Clean": 1.0})
        stroke(d, "knife", [(120, 250), (190, 70), (280, 250), (380, 70), (470, 230)],
               size=46, pressure=0.9, params={"Smudge": 0.9})
        return shot(d)

    def airbrush():
        d = sheet(560, 300)
        stroke(d, "airbrush", wave(70, 500, 120, amp=30), "#8e44ad", size=70,
               pressure=0.8, params={"Opacity": 0.5, "Hardness": 0.12})
        stroke(d, "airbrush", wave(70, 500, 200, amp=20), "#16a085", size=48,
               pressure=0.9, params={"Opacity": 0.7, "Hardness": 0.6})
        return shot(d)

    def eraser():
        d = sheet(560, 300)
        stroke(d, "oil", wave(50, 510, 150, amp=40), "#2980b9", size=64, pressure=0.95,
               params={"Loading": 0.9, "Thinners": 0.1, "Thickness": 0.5,
                       "Insta-Dry": 1.0, "Auto Clean": 1.0})
        stroke(d, "eraser", [(180, 40), (240, 260)], size=40, pressure=0.9,
               params={"Softness": 0.1, "Opacity": 1.0})
        stroke(d, "eraser", [(330, 40), (390, 260)], size=40, pressure=0.6,
               params={"Softness": 0.9, "Opacity": 0.6})
        return shot(d)

    one("t_pencil", pencil)
    one("t_oil_wet", oil_wet)
    one("t_oil_dry", oil_dry)
    one("t_watercolour", watercolour)
    one("t_knife", knife)
    one("t_airbrush", airbrush)
    one("t_eraser", eraser)

    # -- the canvas tooth, at two grain depths ------------------------------
    def tooth(depth):
        def build():
            d = sheet(420, 240)
            d.grain_depth = depth
            stroke(d, "pencil", wave(40, 380, 120, amp=28), "#2b2b33", size=26,
                   pressure=0.45, params={"Grain": 0.9, "Softness": 0.2})
            return shot(d)
        return build

    one("grain_deep", tooth(0.9))
    one("grain_flat", tooth(0.05))

    # -- the light, swung round the same impasto ----------------------------
    def lit(angle, elev, inten=1.0):
        def build():
            d = sheet(420, 240)
            stroke(d, "oil", wave(50, 370, 120, amp=34), "#d8cdb6", size=58,
                   pressure=1.0, params={"Loading": 1.0, "Thinners": 0.0,
                                         "Thickness": 1.0, "Insta-Dry": 1.0,
                                         "Auto Clean": 1.0})
            d.light_angle, d.light_elev, d.light_intensity = angle, elev, inten
            return shot(d)
        return build

    one("light_135", lit(135, 45))
    one("light_315", lit(315, 25))
    one("light_flat", lit(135, 80, 0.2))

    # -- blend modes, the same top layer over the same base -----------------
    def blended(mode):
        def build():
            d = sheet(360, 220)
            stroke(d, "oil", wave(30, 330, 90, amp=24), "#e8a33a", size=70,
                   pressure=1.0, params={"Loading": 0.9, "Thinners": 0.1,
                                         "Thickness": 0.3, "Insta-Dry": 1.0,
                                         "Auto Clean": 1.0})
            top = d.new_layer("Glaze")
            top.blend = mode
            stroke(d, "oil", [(40, 180), (330, 50)], "#2d7fd0", size=70, pressure=1.0,
                   params={"Loading": 0.9, "Thinners": 0.1, "Thickness": 0.3,
                           "Insta-Dry": 1.0, "Auto Clean": 1.0})
            return shot(d)
        return build

    IM["_blends"] = []
    for mode in ("Normal", "Multiply", "Screen", "Overlay", "Soft Light", "Difference"):
        try:
            IM["_blends"].append((mode, blended(mode)()))
        except Exception as e:
            print(f"demo blend {mode} failed: {e}")

    # -- the punch well, from a real transparent PNG ------------------------
    def punch_stencil():
        """A transparent PNG with a word cut out of it — what a person drops on the
        well. The silhouette is wide and short because the punch is fitted to half
        the canvas, and letters that wide are letters you can read in the hole."""
        qi = QImage(600, 190, QImage.Format_ARGB32)
        qi.fill(Qt.transparent)
        p = QPainter(qi)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont("Noto Sans")
        f.setPixelSize(150)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#000000"))
        p.drawText(QRectF(0, 0, 600, 190), int(Qt.AlignCenter), "PUNCH")
        p.end()
        return qi

    def punched():
        # Paint right across the canvas: a hole only reads where there was paint,
        # and a hole in the gap between two strokes is a picture of nothing.
        d = sheet(440, 250)
        for i, (y, col) in enumerate(((50, "#1f4e9c"), (125, "#7a3fa0"),
                                      (200, "#c0392b"))):
            stroke(d, "oil", wave(-20, 460, y, amp=22, n=30), col, size=110,
                   pressure=1.0, params={"Loading": 1.0, "Thinners": 0.05,
                                         "Thickness": 0.5, "Insta-Dry": 1.0,
                                         "Auto Clean": 1.0})
        before = shot(d)
        WIN.punch_from_image(punch_stencil(), "stencil", through=True)
        return before, shot(d)

    try:
        IM["punch_before"], IM["punch_after"] = punched()
    except Exception as e:
        print("demo punch failed:", e)
    def on_checker(qi):
        """A transparent PNG as a person sees one — over the checkerboard every
        picture editor draws transparency as. Flattening it to RGB instead would
        make the surround black and the figure a black rectangle."""
        out = QImage(qi.size(), QImage.Format_RGB888)
        p = QPainter(out)
        for y in range(0, qi.height(), 12):
            for x in range(0, qi.width(), 12):
                light = ((x // 12) + (y // 12)) % 2 == 0
                p.fillRect(x, y, 12, 12, QColor("#ffffff" if light else "#d8dee2"))
        p.drawImage(0, 0, qi)
        p.end()
        return _pil(out)

    try:
        IM["punch_png"] = on_checker(punch_stencil())
    except Exception as e:
        print("demo punch_png failed:", e)

    # -- one finished-looking painting for the covers and the openers -------
    def painting():
        d = sheet(760, 460)
        stroke(d, "watercolour", wave(0, 760, 120, amp=60, n=48), "#8fb8d8", size=170,
               pressure=0.7, params={"Thinners": 0.6, "Loading": 0.6,
                                     "Color Bleed": 0.8, "Paper Wet": 1.0,
                                     "Insta-Dry": 0.0})
        stroke(d, "watercolour", wave(0, 760, 330, amp=40, n=48), "#c7b48a", size=200,
               pressure=0.7, params={"Thinners": 0.6, "Loading": 0.6,
                                     "Color Bleed": 0.8, "Paper Wet": 1.0,
                                     "Insta-Dry": 0.0})
        stroke(d, "oil", [(80, 330), (180, 170), (280, 330)], "#2f6b4f", size=70,
               pressure=1.0, params={"Loading": 0.95, "Thinners": 0.05,
                                     "Thickness": 0.9, "Insta-Dry": 0.0,
                                     "Auto Clean": 1.0})
        stroke(d, "oil", [(300, 340), (430, 150), (560, 340)], "#3f7a56", size=84,
               pressure=1.0, params={"Loading": 0.95, "Thinners": 0.05,
                                     "Thickness": 0.9, "Insta-Dry": 0.0,
                                     "Auto Clean": 0.0})
        stroke(d, "knife", [(60, 360), (700, 390)], size=60, pressure=0.9,
               params={"Smudge": 0.85})
        stroke(d, "pencil", wave(500, 720, 200, amp=30), "#4a3b2a", size=14,
               pressure=0.7, params={"Grain": 0.9, "Softness": 0.2})
        return shot(d)

    one("painting", painting)
    return IM


# =================================================================== live window
def settle(w):
    """Let the pods finish laying themselves out before anything is photographed.

    `select_tool()` rebuilds the tool-settings strip -- `deleteLater()` on the old
    widgets, new ones added -- and then asks the pod how tall it is in the same
    breath. On a desktop the window gets a resize and a repaint and that sorts
    itself out; offscreen, with several tool changes in a row and no event loop
    running between them, the strip keeps the geometry of a previous arrangement
    and the grab comes out with the top of the pod blank and two labels on top of
    each other. So: run the queue, flush the deferred deletes, activate each pod's
    layout, and put the pods back in their corners -- which is the call a resize
    makes anyway. Nothing in the app is changed by any of this.
    """
    for _ in range(8):
        app.processEvents()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    for name in ("tools_pod", "colour_pod", "layers_pod", "punch_pod"):
        pod = getattr(w, name, None)
        if pod is None:
            continue
        lay = pod.layout()
        if lay is not None:
            lay.activate()
        pod.adjustSize()
    w._reposition_pods()
    for _ in range(8):
        app.processEvents()


def capture_window():
    """ONE timeout-guarded attempt at the live main window, its pods and its dialogs.
    Returns a dict (possibly empty). Never raises."""
    global WIN
    IM: dict = {}

    def build():
        w = DA.Main()
        w.setAttribute(Qt.WA_DontShowOnScreen, True)
        w.resize(1280, 820)
        w.show()
        for _ in range(18):
            app.processEvents()
        return w

    w = _with_timeout(60, build)
    if w is None:
        return IM
    WIN = w

    # Something on the canvas before the window is photographed: an empty sheet of
    # paper is a true picture of the app and a useless one.
    try:
        stroke(w.doc, "oil", wave(120, 760, 240, amp=70, n=44), "#2f6b4f", size=80,
               pressure=1.0, params={"Loading": 0.95, "Thinners": 0.05,
                                     "Thickness": 0.8, "Insta-Dry": 0.0,
                                     "Auto Clean": 1.0})
        stroke(w.doc, "watercolour", wave(100, 800, 430, amp=50, n=44), "#8fb8d8",
               size=150, pressure=0.7, params={"Thinners": 0.6, "Loading": 0.6,
                                               "Color Bleed": 0.8, "Paper Wet": 1.0,
                                               "Insta-Dry": 0.0})
        w.select_tool("oil")
        # The pod's swatch, hex box and R/G/B boxes are refreshed when the wheel is
        # *clicked*; set_rgb() alone leaves them saying whatever they said before.
        # Asked for here so the Color pod in the picture shows the colour the brush
        # in the picture is holding.
        w.picker.set_rgb(*_hex("#2f6b4f"))
        w._refresh_swatch()
        w.canvas.refresh_cache()
        w.zoom_fit()
        settle(w)
    except Exception as e:
        print("canvas seed failed:", e)

    for key, attr in (("workspace", None), ("pod_tools", "tools_pod"),
                      ("pod_colour", "colour_pod"), ("pod_layers", "layers_pod"),
                      ("pod_punch", "punch_pod")):
        try:
            IM[key] = _grab(w if attr is None else getattr(w, attr))
        except Exception as e:
            print(f"{key} grab failed:", e)

    # The keys the app itself answers to, for the guide's shortcut chapter (JAN-740).
    # Read off the live window, so a key that changes in the app changes in the guide
    # at the next build and one that only ever existed in the guide cannot exist.
    IM["shortcuts"] = guide_shortcuts.collect(w)

    # The tool-settings strip, one grab per tool: it is rebuilt per tool, and the
    # settings are most of what there is to say about a brush.
    strips = []
    for t in DA.TOOLS:
        try:
            w.select_tool(t["id"])
            settle(w)
            strips.append((t["name"], t["glyph"], _grab(w.tools_pod)))
        except Exception as e:
            print(f"tool strip {t['id']} grab failed:", e)
    IM["_strips"] = strips
    w.select_tool("oil")

    # Dialogs, driven through the real commands; _cap_exec stores each by title.
    def drive(fn, *a):
        _with_timeout(20, lambda: (fn(*a), [app.processEvents() for _ in range(6)]))

    drive(w.edit_lighting)        # 'Canvas Lighting'
    drive(w.new_doc)              # 'New Painting'
    IM["_dialogs"] = dict(DGRABS)
    return IM


def capture():
    IM = capture_window()
    IM.update(capture_demos())
    try:
        if WIN is not None:
            WIN.close()
    except Exception:
        pass
    return IM


# ------------------------------------------------------------------- image out
def datauri(im, maxw=1100, quality=82):
    if im.mode != "RGB":
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
        im = bg
    if im.width > maxw:
        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# ------------------------------------------------------------------- content DSL
def fig(im, cap, cls=""):
    if im is None:
        return ""
    uri = im if isinstance(im, str) else datauri(im)
    c = f" {cls}" if cls else ""
    return (f'<figure class="f{c}"><img src="{uri}" alt="{H.escape(cap)}">'
            f"<figcaption>{cap}</figcaption></figure>")


def proc(title, *steps, intro=""):
    lis = "".join(f"<li>{s}</li>" for s in steps)
    pre = f"<p>{intro}</p>" if intro else ""
    return (f'<div class="proc"><p class="proc-h">To {title}</p>{pre}'
            f'<ol class="steps">{lis}</ol></div>')


def note(body):
    return f'<div class="cal note"><span class="cal-k">Note</span>{body}</div>'


def tip(body):
    return f'<div class="cal tip"><span class="cal-k">Tip</span>{body}</div>'


def caution(body):
    return f'<div class="cal caution"><span class="cal-k">Remember</span>{body}</div>'


def K(x):
    return f"<kbd>{x}</kbd>"


def _tbl(headers, rows):
    th = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="ref"><tr>{th}</tr>{body}</table>'


# Lists built live from the app's own tables, so the manual cannot drift from the code.
WHAT_IT_IS_FOR = {
    "pencil": "Dry lead that catches the canvas tooth. Light pressure skips over the "
              "grain the way a real pencil does; heavy pressure fills it in.",
    "oil": "The signature brush. Thick, wet paint that mixes with whatever is still "
           "wet underneath and stands up off the canvas to catch the light.",
    "watercolour": "A wet wash that keeps spreading after the stroke ends — the "
                   "bleed runs when you let go, so edges feather into the paper.",
    "knife": "Moves paint that is already there instead of adding any. Drag it "
             "through two colours and they smear into each other.",
    "airbrush": "A soft, even spray with no grain at all — gradients, glows, and "
                "the shading a brush would streak.",
    "eraser": "Takes coverage back off the layer, softly or hard, as much or as "
              "little as the Opacity says.",
}

PARAM_NOTES = {
    "Softness": "How far the dab's edge is spread and lightened.",
    "Grain": "How much the canvas tooth breaks the stroke up. 0 ignores the grain.",
    "Tilt": "The lean of the lead, for a broader edge.",
    "Loading": "How much paint is on the brush — how far a stroke goes before it thins.",
    "Thinners": "Dilutes the paint: thinner, more transparent, less height.",
    "Thickness": "How far the paint stands off the canvas, so how hard it catches "
                 "the light.",
    "Insta-Dry": "Off, paint stays wet and the next stroke mixes with it. On, every "
                 "stroke sits on top dry.",
    "Auto Clean": "On, the brush is rinsed between strokes. Off, it carries the last "
                  "stroke's colour into the next one.",
    "Color Bleed": "How far the wash runs when you let go of the stroke.",
    "Paper Wet": "How wet the paper is under the wash — wetter paper bleeds further.",
    "Smudge": "How much paint the knife picks up and carries.",
    "Opacity": "How solid the spray goes down (on the eraser, how much it takes off).",
    "Hardness": "The edge of the spray cone — low is a soft cloud, high a defined disc.",
}


def _tools_tbl():
    rows = [(f"{t['glyph']} <b>{H.escape(t['name'])}</b>",
             WHAT_IT_IS_FOR.get(t["id"], ""),
             ", ".join(H.escape(p) for p, _d in t["params"]) or "—")
            for t in DA.TOOLS]
    return _tbl(["Tool", "What it is for", "Its own settings"], rows)


def _params_tbl(tool):
    rows = [(H.escape(p), PARAM_NOTES.get(p, ""), f"{d:g}") for p, d in tool["params"]]
    return _tbl(["Setting", "What it does", "Starts at"], rows)


def _blend_tbl():
    cells = ", ".join(f"<b>{H.escape(b)}</b>" for b in DA.BLEND_MODES)
    return (f"<p>{cells}.</p><p>There are {len(DA.BLEND_MODES)} of them, and they are "
            f"the same family PAINTcanvas uses, so a habit learnt in one app carries "
            f"to the other.</p>")


# ------------------------------------------------------------------- the manual
def manual_parts(IM):
    D = IM.get("_dialogs", {})

    def dlg(*names):
        for n in names:
            if n in D:
                return D[n]
        return None

    def f(k, cap, cls=""):
        return fig(IM.get(k), cap, cls)

    def tool(tid):
        return DA.TOOL_BY_ID[tid]

    parts = []

    # ============================================================ PART I — basics
    ch = []
    ch.append(("Welcome to DIGITALartist", "<p class='lede'>DIGITALartist is a "
        "natural-media painting studio in the tradition of <b>ArtRage</b>. It is not a "
        "raster brush that stamps coloured circles: the paint is a material. Every "
        "layer tracks the pigment's colour, how much of the canvas it covers, how "
        "<i>wet</i> it still is and how far it stands off the paper — and the whole "
        "thing is lit, so thick paint casts its own shadow.</p>", [
      ("What DIGITALartist is for", f"""
<p>Painting, rather than image editing. Oil that mixes wet-on-wet, watercolour that
bleeds into the paper after you let go, pencil that skips over the canvas tooth, a
palette knife that smears paint already laid down. If you want layers, selections,
filters and retouching, its sibling <b>just a… PAINTcanvas</b> is the raster editor and
<b>just a… GRAPHICartist</b> is the vector one. This is the one with wet paint in it.</p>
{f('workspace', 'The DIGITALartist workspace: the painting fills the window, and the controls float over it as pods.')}
{note('The paint engine is NumPy, and the compositing is done per stroke over the dab’s own region rather than over the whole canvas — which is why a big brush on a big painting still feels like a brush.')}"""),
      ("The workspace: a canvas and four pods", f"""
<p>There is no docked furniture. The painting fills the window and four <b>pods</b>
float over it, in the corners, the way a real studio puts things within reach:</p>
<ul>
<li><b>Tools</b>, bottom left — the six tools, the brush <b>Size</b> and
<b>Pressure</b>, and the settings strip for whichever tool is picked.</li>
<li><b>Color</b>, bottom right — the colour wheel, a hex box, R/G/B boxes and your
samples.</li>
<li><b>Layers</b>, top right — the layer stack, its blend mode and its opacity.</li>
<li><b>Punch Well</b>, top left — the stencil well (see <i>The Punch Well</i>).</li>
</ul>
<div class="catgrid">
<div class="cat-card">{f('pod_tools', 'The Tools pod — tools, Size, Pressure, and this tool’s own settings.')}</div>
<div class="cat-card">{f('pod_colour', 'The Color pod — wheel, hex, R/G/B and samples.')}</div>
<div class="cat-card">{f('pod_layers', 'The Layers pod — the stack, its blend mode and its opacity.')}</div>
<div class="cat-card">{f('pod_punch', 'The Punch Well — drop a transparent PNG on it.')}</div>
</div>
{tip('The pods reposition themselves when the window is resized, so they stay in the corners rather than drifting over the middle of your painting.')}"""),
      ("Your first stroke", f"""
{proc('paint something',
  "Pick a tool in the <b>Tools</b> pod — the oil brush 🖌 is the one to start with.",
  "Pick a colour in the <b>Color</b> pod: click the wheel, or type a hex value and press Enter.",
  "Set <b>Size</b> and <b>Pressure</b>. Pressure is what decides how much paint goes down, "
  "and on the dry media it decides whether the canvas tooth shows through.",
  "Drag on the canvas.")}
{f('t_oil_wet', 'An oil stroke through a wet one: the brush carries colour, so the crossing mixes to green rather than covering.')}"""),
      ("Starting, saving and opening a painting", f"""
<p><b>File ▸ New…</b> ({K('Ctrl')}+{K('N')}) asks for a width and a height in pixels and
gives you a fresh canvas with its own grain. <b>File ▸ Save</b> ({K('Ctrl')}+{K('S')})
writes a <code>{DA.NATIVE_EXT}</code> project — every layer with its colour, coverage,
wetness and height, the canvas grain, the lighting and the punches — so a painting can
be put down half-finished and picked up still wet.</p>
{fig(dlg('New Painting'), 'File ▸ New… — the size of the canvas, in pixels.')}
{caution(f'A <code>{DA.NATIVE_EXT}</code> file is the only format that keeps the wet paint. <b>Export Image</b> writes what the painting <i>looks</i> like; it cannot be opened back as a painting.')}""")]))

    ch.append(("The Canvas and its Light", "<p class='lede'>Two things every stroke in "
        "this app is affected by: the tooth of the canvas, and where the light is "
        "coming from.</p>", [
      ("The canvas grain", f"""
<p>Every painting is given a tileable <b>grain</b> — a height field standing in for the
tooth of the paper or canvas — and it is <i>shared</i> by every layer, because it is one
sheet of paper. Dry media are gated by it: at low pressure only the high points of the
weave take pigment, which is the skip a pencil makes on rough paper, and at high
pressure the hollows fill in too.</p>
<div class="catgrid">
<div class="cat-card">{f('grain_deep', 'A light pencil stroke on a deep tooth — only the high points take lead.')}</div>
<div class="cat-card">{f('grain_flat', 'The same stroke with the grain almost flattened.')}</div>
</div>"""),
      ("Canvas lighting", f"""
<p><b>Canvas ▸ Lighting…</b> swings the light around the painting. <b>Angle</b> is a
compass bearing, <b>Elevation</b> is how high the lamp is, and <b>Intensity</b> is how
hard it throws. The light falls on the canvas tooth <i>and</i> on the height of the paint
itself, so a thick impasto stroke lights from one side and shades on the other.</p>
{fig(dlg('Canvas Lighting'), 'Canvas ▸ Lighting… — angle, elevation and intensity, applied live.')}
<div class="catgrid assets">
<div class="cat-card">{f('light_135', 'Light from the north-west at 45°.')}</div>
<div class="cat-card">{f('light_315', 'The same paint, lit from the south-east and lower.')}</div>
<div class="cat-card">{f('light_flat', 'Nearly overhead and turned down — the relief almost disappears.')}</div>
</div>
{note('Nothing about the paint changed between those three pictures. The light did. Height is stored per layer, so relighting a finished painting costs nothing and loses nothing.')}"""),
      ("Why this matters for thick paint", f"""
<p>A brush with its <b>Thickness</b> up builds height as well as colour. That height is
what the light catches, so impasto reads as raised rather than merely pale — and it is
also what the <b>Palette Knife</b> pushes around. If a stroke looks flat, the two things
to check are the brush's Thickness and the lighting's Intensity.</p>""")]))

    parts.append(("Part I", "Getting Started", ch))

    # ============================================================ PART II — the paint
    ch = []
    ch.append(("How the Paint Works", "<p class='lede'>Four quantities per layer, and "
        "every tool is a different way of changing them.</p>", [
      ("Colour, coverage, wetness, height", f"""
<p>Each layer holds four coupled fields over the same pixels:</p>
{_tbl(['Quantity', 'What it is'], [
  ('<b>Colour</b>', 'The pigment’s RGB — what colour the paint on this pixel is.'),
  ('<b>Coverage</b> (alpha)', 'How much of the canvas the paint hides there.'),
  ('<b>Wet</b>', 'How wet it still is. Wet paint mixes with the next stroke; dry paint '
                 'does not.'),
  ('<b>Height</b>', 'How far the paint stands off the canvas — what the light catches.'),
])}
<p>That is the whole model, and everything else in this guide follows from it. A pencil
writes colour and coverage and leaves wet alone. Oil writes all four. The knife moves
colour and height without adding any. The eraser takes coverage away.</p>"""),
      ("Wet on wet, and Insta-Dry", f"""
<p>With <b>Insta-Dry</b> off, the oil brush picks up the wet colour it passes over and
carries it — a running <i>colour on the brush</i> — so a blue stroke dragged through a
wet yellow one comes out green where they cross, and goes on carrying some of that green
afterwards. With Insta-Dry on, every stroke treats the surface as dry and simply stacks
on top.</p>
<div class="catgrid">
<div class="cat-card">{f('t_oil_wet', 'Insta-Dry off: the strokes mix where they cross.')}</div>
<div class="cat-card">{f('t_oil_dry', 'Insta-Dry on: the blue sits on top of the yellow.')}</div>
</div>
{tip('<b>Auto Clean</b> is the other half of this. Leave it on and the brush is rinsed between strokes; turn it off and the colour you finished the last stroke with starts the next one — which is how you drag one colour across a painting and watch it change.')}"""),
      ("The watercolour bleed", f"""
<p>Watercolour is the one medium that keeps working after you let go. A wash lays down
pigment and a <b>wet film</b>; when the stroke ends the wet film diffuses — colour and
coverage spread into the surrounding paper and the film dries off as it goes. That is
the soft, feathered edge, and <b>Color Bleed</b> is how far it runs.</p>
{f('t_watercolour', 'Two washes, bled at the end of the stroke. The edges are not drawn soft — they ran.')}
{note('The bleed is bounded: a fixed number of diffusion passes over the stroke’s own bounding box, not a fluid simulation over the whole canvas. It is there to feel right at painting speed.')}""")]))

    ch.append(("The Tools", "<p class='lede'>Six of them, each a different way of "
        "putting paint on — or taking it off.</p>", [
      ("The six at a glance", f"""
{_tools_tbl()}
<p><b>Size</b> and <b>Pressure</b> at the top of the pod belong to every tool; the strip
below them is rebuilt for whichever tool is picked. Picking a tool also puts its own
default size back.</p>
<div class="catgrid assets">
{''.join(f'<div class="cat-card">{fig(im, H.escape(f"{glyph} {name}"))}</div>'
         for name, glyph, im in IM.get('_strips', []))}
</div>"""),
      ("Pencil", f"""
<p>{WHAT_IT_IS_FOR['pencil']}</p>
{_params_tbl(tool('pencil'))}
{f('t_pencil', 'The same pencil at three pressures: skipping, half-filled, and pressed home.')}"""),
      ("Oil Brush", f"""
<p>{WHAT_IT_IS_FOR['oil']}</p>
{_params_tbl(tool('oil'))}
{proc('mix a colour on the canvas rather than in the pod',
  "Turn <b>Insta-Dry</b> off and <b>Auto Clean</b> off.",
  "Lay a stroke of the first colour.",
  "Pick the second colour and drag it through the first while it is still wet.",
  "The crossing mixes, and the brush carries the mixture onward — keep going and watch "
  "the stroke change colour along its length.")}"""),
      ("Watercolor", f"""
<p>{WHAT_IT_IS_FOR['watercolour']}</p>
{_params_tbl(tool('watercolour'))}
{tip('Turn <b>Insta-Dry</b> on for a watercolour that does not run — useful for a hard edge against a wash that does.')}"""),
      ("Palette Knife", f"""
<p>{WHAT_IT_IS_FOR['knife']}</p>
{_params_tbl(tool('knife'))}
{f('t_knife', 'Two thick bands of wet oil, dragged through with the knife.')}
{note('The knife adds no colour at all — it only moves what is there, which is why it does nothing on a bare canvas.')}"""),
      ("Airbrush", f"""
<p>{WHAT_IT_IS_FOR['airbrush']}</p>
{_params_tbl(tool('airbrush'))}
{f('t_airbrush', 'A soft wide spray, and a harder narrow one over it.')}"""),
      ("Eraser", f"""
<p>{WHAT_IT_IS_FOR['eraser']}</p>
{_params_tbl(tool('eraser'))}
{f('t_eraser', 'A hard full-opacity erase, and a soft half-opacity one.')}
{caution('The eraser works on the <i>active layer</i> only. If a stroke will not come off, check which layer is selected in the Layers pod.')}""")]))

    ch.append(("Colour", "<p class='lede'>A wheel, a hex box, three numbers and a row "
        "of samples.</p>", [
      ("Picking a colour", f"""
<p>The <b>Color</b> pod's wheel sets hue round the rim and lightness and saturation in
the middle. Underneath it: a swatch of the current colour, a <code>#rrggbb</code> box you
can type into and press Enter, and <b>R</b>/<b>G</b>/<b>B</b> boxes from 0 to 255. All
four stay in step — move the wheel and the numbers follow.</p>
{f('pod_colour', 'The Color pod.')}"""),
      ("Samples", f"""
<p>Twelve samples come with the app; the <b>+</b> button stores whatever is on the brush
now as another one. Click a sample to paint with it.</p>"""),
      ("The eyedropper", f"""
<p><b>Alt</b>-click anywhere on the painting to pick that colour up off the canvas — and
that is the <i>composited</i> colour, so it is the colour you can see, lighting and
layers and all, not the raw pigment of one layer.</p>
{tip('Alt and the right button works too, so an eyedrop and a right-drag pan are the same hand.')}""")]))

    parts.append(("Part II", "The Paint", ch))

    # ============================================================ PART III — layers etc
    ch = []
    ch.append(("Layers", "<p class='lede'>A stack of sheets of paint over one shared "
        "canvas.</p>", [
      ("The stack", f"""
<p>The <b>Layers</b> pod lists them top-down, newest above. <b>+</b> adds one above the
current layer, <b>🗑</b> deletes it, and <b>▲</b>/<b>▼</b> move it up and down the stack.
The selected row is the <b>active layer</b> — the one every stroke goes on.</p>
{f('pod_layers', 'The Layers pod: the stack, the blend mode, and this layer’s opacity.')}
{tip(f'Press {K("X")} to hide and show the active layer — the quickest way to check what a glaze is actually contributing.')}"""),
      ("Blend modes", f"""
<p>Each layer mixes with the ones under it by a <b>blend mode</b>:</p>
{_blend_tbl()}
<div class="catgrid assets">
{''.join(f'<div class="cat-card">{fig(im, H.escape(mode))}</div>'
         for mode, im in IM.get('_blends', []))}
</div>"""),
      ("Opacity", f"""
<p>The pod's <b>Opacity</b> slider is how much of the layer shows through to the ones
below — not how solid its paint is. (The airbrush has an Opacity of its own, and that one
<i>is</i> how solid the paint goes down. Two different things, deliberately named the
same way they are named in the programs this one is modelled on.)</p>"""),
      ("One canvas, many layers", f"""
<p>The grain and the lighting belong to the <i>painting</i>, not to a layer, because
there is one sheet of paper. So layers can be reordered and relit freely and the canvas
underneath them never changes.</p>""")]))

    ch.append(("The Punch Well", "<p class='lede'>Drop a transparent PNG on the well and "
        "its shape is knocked through the paint — without erasing any.</p>", [
      ("What a punch is", f"""
<p>CraftArtist's word, because that is the word the people who asked for this were
looking for. A <b>punch</b> is a stencil: the transparency of a picture is traced into a
shape, and that shape is cut out of the painting at <i>composite</i> time. Nothing is
erased. Move the punch and the hole moves with it; delete the punch and the hole heals;
the paint underneath was never touched.</p>
<div class="catgrid assets">
<div class="cat-card">{f('punch_png', 'The stencil — a PNG whose shape is opaque and whose surround is transparent.')}</div>
<div class="cat-card">{f('punch_before', 'The painting before.')}</div>
<div class="cat-card">{f('punch_after', 'And punched through, down to the bare paper.')}</div>
</div>"""),
      ("Using the well", f"""
{proc('punch a shape through a painting',
  "Drag a transparent PNG onto the <b>Punch Well</b> pod — or click the well and pick "
  "one, or use <b>Punch ▸ Punch from a PNG…</b>.",
  "The shape appears as a punch, centred, with boxes for its position and size.",
  "Drag the numbers to move or resize it. The hole follows.",
  "<b>Punch ▸ Release Punch</b> takes it away again and the paint comes back.")}
<p>The well accepts {", ".join(f"<code>{H.escape(e)}</code>" for e in DA.PunchWell.EXTS)},
and a picture dropped straight from another program if it carries one.</p>"""),
      ("Through, or this layer only", f"""
<p>A punch is aimed at either:</p>
<ul>
<li><b>Punch Through (all layers)</b> — the hole goes down to the bare canvas. This is the
default, because to the person looking at it a painting is one picture.</li>
<li><b>Punch This Layer Only</b> — the hole is cut in the active layer and whatever is
on the layer below shows through it.</li>
</ul>
{note('A punch aimed at a layer that is later deleted has nothing left to cut, so it goes with it.')}"""),
      ("What it is good for", f"""
<p>Lettering knocked out of a painted background, a shaped vignette, a motif repeated
across a series. Because the punch is live, the shape can be nudged after the fact — which
is the thing an eraser cannot do.</p>""")]))

    parts.append(("Part III", "Layers and the Punch", ch))

    # ============================================================ PART IV — reference
    ch = []
    ch.append(("Looking at the Painting", "<p class='lede'>Zoom, pan, and the two quick "
        "flips.</p>", [
      ("Zoom and pan", f"""
<p><b>View ▸ Zoom In</b> / <b>Zoom Out</b> ({K('Ctrl')}+{K('+')} and
{K('Ctrl')}+{K('-')}), the scroll wheel, or <b>View ▸ Fit</b> ({K('Ctrl')}+{K('0')}) to
put the whole painting in the window. To pan: drag with the <b>right button</b>, with the
<b>middle button</b>, or hold {K('Shift')} and drag with the left.</p>
{note('A right-press that never travels is not a pan — it is still the Alt eyedropper, so nothing was taken away by making the right button pan (JAN-417).')}"""),
      ("Quick flip", f"""
<p>{K('H')} and {K('V')} flip the <i>view</i> horizontally and vertically — the painter's
trick of looking at a picture in a mirror to see what is wrong with the drawing. The
painting itself is not changed and the keys toggle, so press again to come back.</p>"""),
      ("Light, dark and glass", f"""
<p>DIGITALartist follows the desktop's own light or dark scheme. <b>View ▸ Appearance</b>, or
the ◐ button at the right-hand end of the menu bar, overrides it with <b>Light</b> or
<b>Dark</b>, or goes back to <b>Follow desktop</b>. The <i>canvas</i> is deliberately left
alone: a painting is painted on paper, and the paper is the colour the painting says it is.</p>
<p>Below those three is <b>Glass</b>. With it ticked, the menu bar, the floating panels and
the desk around the canvas become see-through, and the desktop frosts the wallpaper behind
them, in light or dark glass to match. The canvas stays solid, exactly as it is painted. Dialogs stay solid. Menus, right-click menus, drop-down lists and tooltips are glass too when the desktop
frosts pop-up menus as well (on Hyprland, <code>decoration:blur:popups</code>); where it does not, and on
Windows, they keep the solid look. The window opens already glass: DIGITALartist remembers what the
desktop said last time, and still asks it every time it opens. Glass is off
until you tick it.</p>
<p>The frost comes from the desktop, not from the app, so glass needs a desktop that frosts
windows: Hyprland with frost allowed for this app, or Windows 11 version 22H2 or later with
<b>Settings ▸ Personalisation ▸ Colours ▸ Transparency effects</b> on. Anywhere else
<b>Glass</b> is greyed out, the reason is written under it, and the window stays solid. If the
desktop stops frosting while the app is open, the window turns solid by itself.</p>
{note('Text on glass is kept readable: the app looks at your wallpaper and makes the glass more solid where a light or busy wallpaper would make the text hard to read. Switching Glass on takes effect the next time the app is opened; switching it off takes effect at once.')}""")]))

    ch.append(("Saving, Exporting and Undo", "", [
      ("The project format", f"""
<p><code>{DA.NATIVE_EXT}</code> keeps everything: every layer's colour, coverage, wet film
and height, the shared canvas grain, the lighting, the blend modes and opacities, and the
punches. It is the only format that can be opened back as a painting.</p>"""),
      ("Exporting a picture", f"""
<p><b>File ▸ Export Image (PNG/JPG)…</b> writes the lit composite — the painting as it
looks — as a PNG or a JPEG. That is the file to send someone or put on a wall; it has no
layers and no wet paint in it.</p>
{proc('finish and export',
  "Set the lighting the way you want the paint to read (<b>Canvas ▸ Lighting…</b>).",
  f"Save the project first with {K('Ctrl')}+{K('S')} so the wet copy survives.",
  "Choose <b>File ▸ Export Image (PNG/JPG)…</b> and pick a name.",
  "PNG for a lossless copy, JPG for a smaller one.")}"""),
      ("Undo", f"""
<p><b>Edit ▸ Undo</b> ({K('Ctrl')}+{K('Z')}) and <b>Edit ▸ Redo</b>
({K('Ctrl')}+{K('Y')}). A snapshot is taken at the start of every stroke.</p>
{caution('The undo history holds the last 20 strokes, because a snapshot of a painting is the whole four-field stack and they are not small. Save often; that is what the project file is for.')}""")]))

    ch.append(("Troubleshooting", "<p class='lede'>Quick answers to common snags.</p>", [
      ("Common questions", f"""<dl class="gloss">
<dt>My stroke is barely visible.</dt><dd>Raise <b>Pressure</b>. On the dry media, low
pressure deliberately catches only the high points of the canvas tooth — turn
<b>Grain</b> down if you want a smooth stroke at low pressure.</dd>
<dt>The colours are going muddy.</dt><dd>That is wet-on-wet mixing. Turn the oil brush's
<b>Insta-Dry</b> on, or leave <b>Auto Clean</b> on so the brush is rinsed between
strokes.</dd>
<dt>My thick paint looks flat.</dt><dd>Check the brush's <b>Thickness</b>, and then
<b>Canvas ▸ Lighting…</b> — a low <b>Intensity</b> or a nearly overhead
<b>Elevation</b> flattens all the relief.</dd>
<dt>The palette knife does nothing.</dt><dd>It moves paint rather than adding it, so it
needs paint to move. On a bare canvas there is nothing for it to smear.</dd>
<dt>The eraser will not erase.</dt><dd>It works on the active layer. Check which row is
selected in the <b>Layers</b> pod — and press {K('X')} to confirm you are looking at the
layer you think you are.</dd>
<dt>A hole appeared in my painting.</dt><dd>That is a punch. <b>Punch ▸ Release
Punch</b> takes it away and the paint underneath comes back untouched.</dd>
<dt>My watercolour edges are too soft.</dt><dd>Lower <b>Color Bleed</b> and
<b>Paper Wet</b>, or turn <b>Insta-Dry</b> on for a wash that does not run at all.</dd>
<dt>I exported a PNG and cannot open it back.</dt><dd>An export is a picture of the
painting. Save the <code>{DA.NATIVE_EXT}</code> project as well — that is the one that
keeps the layers and the wet paint.</dd>
</dl>""")]))

    # The app's own keys, collected from the live window in capture() and rendered
    # here, so the guide answers Jan's "add keyboard shortcuts in all help bits" with
    # the real list rather than a typed one (JAN-740).
    ch.append(guide_shortcuts.chapter(IM.get("shortcuts"), K))

    parts.append(("Part IV", "Reference", ch))
    return parts


# ------------------------------------------------------------------- quickstart
def quickstart_sections(IM):
    def f(k, cap, cls=""):
        return fig(IM.get(k), cap, cls)

    S = []
    S.append(("Welcome to DIGITALartist", f"""
<p class="lede">DIGITALartist is a <b>natural-media painting studio</b>: the paint is a
wet, lit material on a textured canvas, not a coloured circle stamped on a grid. Oil
mixes wet-on-wet, watercolour bleeds into the paper, the pencil catches the canvas tooth
and thick paint throws its own shadow.</p>
<p>This Quick Start paints something in six steps. For every tool and setting, open the
<b>User Guide</b> (<b>Help ▸ User Guide</b>).</p>
{f('workspace', 'The window: the painting fills it, and the controls float over it as pods.')}"""))
    S.append(("Step 1 — A canvas", f"""
<p><b>File ▸ New…</b> ({K('Ctrl')}+{K('N')}) asks for a width and a height in pixels.
A thousand by seven hundred is plenty to try things on. Every canvas comes with its own
grain — the tooth that the dry media catch.</p>"""))
    S.append(("Step 2 — A tool and a colour", f"""
<p>Pick a tool in the <b>Tools</b> pod, bottom left: {", ".join(
        f"{t['glyph']} <b>{H.escape(t['name'])}</b>" for t in DA.TOOLS)}. Pick a colour
in the <b>Color</b> pod, bottom right — click the wheel, or type <code>#rrggbb</code> and
press Enter.</p>
<p>Set <b>Size</b> and <b>Pressure</b>. Pressure is the important one: it decides how much
paint goes down and, on the pencil, whether the canvas grain shows through.</p>
{f('t_pencil', 'One pencil, three pressures.')}"""))
    S.append(("Step 3 — Paint, and let the paint mix", f"""
<p>Drag on the canvas. With the <b>Oil Brush</b> 🖌, drag a second colour through the
first while it is still wet and they mix where they cross — the brush carries colour, the
way a real one does.</p>
<div class="catgrid">
<div class="cat-card">{f('t_oil_wet', 'Insta-Dry off: the strokes mix.')}</div>
<div class="cat-card">{f('t_oil_dry', 'Insta-Dry on: the blue sits on top.')}</div>
</div>
{tip('Turn <b>Auto Clean</b> off and the brush keeps the last stroke’s colour into the next one.')}"""))
    S.append(("Step 4 — Wet media and the knife", f"""
<p><b>Watercolor</b> 💧 keeps spreading after you let go — the wash bleeds into the paper
and the edge feathers itself. The <b>Palette Knife</b> 🔪 adds no paint at all: it drags
what is already there, so two thick bands smear into each other.</p>
<div class="catgrid">
<div class="cat-card">{f('t_watercolour', 'Two washes, bled at the end of the stroke.')}</div>
<div class="cat-card">{f('t_knife', 'Thick oil, dragged through with the knife.')}</div>
</div>"""))
    S.append(("Step 5 — Light the paint", f"""
<p><b>Canvas ▸ Lighting…</b> swings the light round the painting. Thick paint has real
height, so where the light comes from changes how the brushwork reads — and nothing about
the paint itself is altered, so you can relight a finished painting any time.</p>
<div class="catgrid">
<div class="cat-card">{f('light_135', 'Lit from the north-west.')}</div>
<div class="cat-card">{f('light_315', 'The same paint, lit from the south-east.')}</div>
</div>"""))
    S.append(("Step 6 — Save and export", f"""
<p>Save the painting with {K('Ctrl')}+{K('S')} as a <code>{DA.NATIVE_EXT}</code> project
— that keeps the layers and the wet paint. When it is finished,
<b>File ▸ Export Image (PNG/JPG)…</b> writes the lit picture to send or print.</p>
{f('painting', 'Washes, impasto, a knife drag and a pencil line — six steps’ worth.')}"""))
    S.append(guide_shortcuts.section(IM.get("shortcuts"), K))
    S.append(("Where to go next", f"""
<p>That is a painting: canvas → tool and colour → paint → wet media → light → export.
The <b>User Guide</b> covers every tool and setting in depth, layers and blend modes, and
the <b>Punch Well</b> — the stencil that knocks a shape through the paint without erasing
any of it. And the other <i>just a…</i> apps work the same way.</p>"""))
    return S


# ------------------------------------------------------------------- CSS (suite style)
CSS = """
:root{ --ink:#232b31; --mute:#64737c; --line:#d7dee3; --accent:#2a7d6b; --accent2:#1d5c50;
  --paper:#ffffff; --band:#eef3f2; --warn:#b5651d; }
*{box-sizing:border-box} body{margin:0;background:#e8edf0;color:var(--ink);
  font:16px/1.62 "Noto Sans",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;}
.page{max-width:840px;margin:28px auto;background:var(--paper);padding:54px 62px;
  box-shadow:0 2px 20px -8px rgba(20,40,50,.35);border-radius:4px;}
h1{font-size:2.3rem;margin:.1em 0 .1em;letter-spacing:-.01em}
.lede{font-size:1.12rem;color:#374249}
p{max-width:68ch} ul,ol,dl{max-width:68ch} li{margin:.22em 0}
code{background:var(--band);padding:1px 5px;border-radius:4px;font-size:.92em}
kbd{display:inline-block;background:#f6f8f9;border:1px solid #c4ced4;border-bottom-width:2px;
  border-radius:5px;padding:0 6px;font:600 .82em/1.5 "Noto Sans",sans-serif;color:#2b3a42;white-space:nowrap}
figure.f{margin:1.3em auto;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--band);max-width:560px}
figure.f img{width:100%;display:block}
figcaption{font-size:.85rem;color:var(--mute);padding:8px 12px;background:var(--band);border-top:1px solid var(--line)}
/* procedures */
.proc{background:#f7fbfa;border:1px solid #cfe2dd;border-left:4px solid var(--accent);
  border-radius:8px;padding:12px 18px 14px;margin:1.3em 0}
.proc-h{font-weight:700;color:var(--accent2);margin:.1em 0 .5em;max-width:none}
ol.steps{margin:.3em 0;padding-left:1.3em} ol.steps li{margin:.3em 0}
/* callouts */
.cal{border-radius:8px;padding:10px 14px 10px 14px;margin:1.1em 0;font-size:.97rem;max-width:68ch;position:relative}
.cal-k{display:inline-block;font-weight:700;font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;
  margin-right:.6em;padding:1px 7px;border-radius:999px;vertical-align:1px}
.cal.note{background:#eef3f6;border:1px solid #cdd9e0}.cal.note .cal-k{background:#3a5566;color:#fff}
.cal.tip{background:#eef7f1;border:1px solid #c7e3d1}.cal.tip .cal-k{background:#2a7d4f;color:#fff}
.cal.caution{background:#fbf2e8;border:1px solid #e8d2b4}.cal.caution .cal-k{background:var(--warn);color:#fff}
/* reference tables */
table.ref{border-collapse:collapse;width:100%;max-width:68ch;margin:1em 0;font-size:.95rem}
table.ref th,table.ref td{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}
table.ref th{background:var(--band)}
dl.gloss dt{font-weight:700;margin-top:.7em;color:#17323a} dl.gloss dd{margin:.1em 0 .1em 1.3em;color:#374249}
/* catalogue grids */
.catgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin:1em 0}
.catgrid.assets{grid-template-columns:repeat(3,1fr)}
.cat-card figure.f{margin:0;max-width:none}
/* back-of-book index */
.index{columns:2;gap:30px}
.idx-let{font-weight:800;color:var(--accent);font-size:1.1rem;margin:.7em 0 .15em;break-after:avoid}
ul.idx{list-style:none;padding:0;margin:0 0 .5em}
ul.idx li{margin:.12em 0;font-size:.92rem;break-inside:avoid;padding-left:1.1em;text-indent:-1.1em}
ul.idx a{color:var(--accent);text-decoration:none}
"""

COVER_CSS = """
.cover{min-height:980px;display:flex;align-items:center;justify-content:center;text-align:center;break-after:page;page-break-after:always}
.cv-inner{max-width:640px;padding:0 40px}
.cv-banner{width:100%;max-width:560px;margin:0 auto 12px;display:block;border-radius:8px}
.cv-kind{font-size:2.5rem;font-weight:800;color:var(--accent);letter-spacing:.01em;margin-top:.3em}
.cv-rule{height:3px;width:120px;background:var(--accent);margin:18px auto}
.cv-sub{color:var(--mute);font-size:1.08rem;max-width:48ch;margin:0 auto}
.cv-date{color:var(--mute);margin-top:2.4em;font-size:.95rem}
.part{min-height:720px;display:flex;flex-direction:column;align-items:center;justify-content:center;
  text-align:center;break-before:page;page-break-before:always;break-after:page;page-break-after:always}
.part .pn{color:var(--accent);font-size:1rem;letter-spacing:.3em;text-transform:uppercase;font-weight:700}
.part .pt{font-size:2.6rem;font-weight:800;margin:.25em 0;color:#17323a;max-width:none}
.part .prule{height:3px;width:90px;background:var(--accent);margin:14px auto}
"""

MANUAL_CSS = """
.contents{margin:1.3em 0 0}
.booktoc{list-style:none;padding:0;margin:0}
.booktoc .part-h{font-size:.8rem;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);
  font-weight:800;margin:1.1em 0 .3em;border-bottom:2px solid var(--line);padding-bottom:3px}
.booktoc .ch{margin:.35em 0;font-weight:600}.booktoc .ch>a{color:var(--ink);text-decoration:none}
.booktoc .n{color:var(--accent);margin-right:.5em;font-variant-numeric:tabular-nums}
.booktoc ul{list-style:none;padding:0 0 0 1.7em;margin:.15em 0 .4em;font-weight:400;font-size:.93rem;columns:2;gap:24px}
.booktoc ul li{margin:.08em 0;break-inside:avoid}.booktoc a:hover{color:var(--accent)}
.chapter{break-before:page;page-break-before:always;margin-top:1em}
.chrule{border-top:4px solid var(--accent);margin-bottom:.4em}
.chrule .cn{display:block;color:var(--accent);font-size:.78rem;letter-spacing:.14em;text-transform:uppercase;margin-top:.5em}
.chrule h2{border:0;margin:.05em 0 .35em;padding:0;font-size:2rem;max-width:none}
h3{font-size:1.2rem;margin:1.7em 0 .4em;color:#17323a;max-width:none}
header.mast{background:var(--accent);color:#fff;border-radius:4px;padding:28px 34px;margin:0 0 .4em}
header.mast h1{margin:0;color:#fff}header.mast p{margin:.3em 0 0;color:#d7ece7;max-width:none}
@media print{ body{background:#fff} .page{box-shadow:none;margin:0;max-width:none;padding:38px 46px}
  h3{break-after:avoid} figure.f{break-inside:avoid} .proc{break-inside:avoid} .cal{break-inside:avoid}
  table.ref{break-inside:auto} .cat-card{break-inside:avoid} }
"""

QS_CSS = """
.toc{columns:2;gap:28px;margin:1em 0 0;padding:0;list-style:none}
.toc li{margin:.25em 0;break-inside:avoid}.toc a{color:var(--ink);text-decoration:none}
.toc a:hover{color:var(--accent)}.toc .n{color:var(--accent);font-weight:700;margin-right:.5em}
h2{font-size:1.5rem;margin:2.2em 0 .5em;padding-top:.5em;border-top:3px solid var(--accent);max-width:none}
h2 .n{color:var(--accent);margin-right:.5em;font-weight:700}
header.mast{background:var(--accent);color:#fff;border-radius:4px;padding:28px 34px}
header.mast h1{margin:0;color:#fff}header.mast p{margin:.3em 0 0;color:#d7ece7;max-width:none}
@media print{ body{background:#fff} .page{box-shadow:none;margin:0;max-width:none} h2{break-after:avoid} figure.f{break-inside:avoid} }
"""


def _banner_uri():
    p = OUT / "banner.png"
    if Image and p.exists():
        return datauri(Image.open(str(p)).convert("RGB"), 900)
    return ""


def cover(kind):
    uri = _banner_uri()
    top = (f'<img class="cv-banner" src="{uri}" alt="">' if uri
           else '<div style="font-size:3rem;font-weight:800;color:var(--accent)">DIGITALartist</div>')
    return (f'<section class="cover"><div class="cv-inner">{top}'
            f'<div class="cv-kind">{kind}</div><div class="cv-rule"></div>'
            f'<div class="cv-sub">just a&hellip; DIGITALartist &mdash; a natural-media painting '
            f'studio in the spirit of ArtRage</div>'
            f'<div class="cv-date">{date.today().strftime("%B %Y")}</div></div></section>')


# ------------------------------------------------------------------- assembly
def build_quickstart(IM):
    S = quickstart_sections(IM)
    toc = "".join(f'<li><span class="n">{i+1}</span><a href="#s{i+1}">{H.escape(t)}</a></li>'
                  for i, (t, _) in enumerate(S))
    body = "".join(f'<h2 id="s{i+1}"><span class="n">{i+1}</span>{H.escape(t)}</h2>\n{b}'
                   for i, (t, b) in enumerate(S))
    doc = f"""<!DOCTYPE html><html lang="en-GB"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>just a… DIGITALartist — Quick Start Guide</title>
<style>{CSS}{COVER_CSS}{QS_CSS}</style>
<div class="page">
{cover('Quick Start Guide')}
<header class="mast"><h1>DIGITALartist — Quick Start</h1>
<p>Paint something in six steps.</p></header>
<h2 style="border:0">Contents</h2><ol class="toc">{toc}</ol>
{body}
<footer style="color:var(--mute);font-size:.85rem;margin-top:3em;border-top:1px solid var(--line);padding-top:1em">
just a… DIGITALartist Quick Start · generated {date.today().isoformat()}.
See <b>Help ▸ User Guide</b> for the full manual.</footer>
</div></html>"""
    (OUT / "quickstart.html").write_text(doc, encoding="utf-8")
    print("wrote quickstart.html:", len(doc) // 1024, "KiB,", len(S), "sections")


def build_index(numbered):
    import re as _re
    from collections import defaultdict
    entries = {}
    secs = []
    for _pt, _pb, pc in numbered:
        for (n, title, intro, secitems) in pc:
            for si, (h, b) in enumerate(secitems, 1):
                anchor = f"c{n}s{si}"
                plain = _re.sub(r"<[^>]+>", " ", h + " " + b)
                secs.append((n, anchor, plain))
                term = _re.sub(r"\s+", " ", h).strip().rstrip("…").strip()
                if term and len(term) < 46:
                    entries.setdefault(term, set()).add((n, anchor))
    TERMS = ["canvas", "grain", "tooth", "lighting", "impasto", "height", "wet",
             "coverage", "pigment", "layer", "blend mode", "opacity", "punch",
             "stencil", "pencil", "oil", "watercolour", "bleed", "palette knife",
             "airbrush", "eraser", "pressure", "size", "loading", "thinners",
             "thickness", "Insta-Dry", "Auto Clean", "colour wheel", "hex",
             "eyedropper", "sample", "zoom", "pan", "flip", "undo", "export",
             "project", "PNG", "pod", "Tools pod", "Color pod", "Layers pod"]
    for t in TERMS:
        for (n, anchor, plain) in secs:
            if _re.search(r"\b" + _re.escape(t) + r"\b", plain, _re.I):
                entries.setdefault(t[0].upper() + t[1:], set()).add((n, anchor))
                break
    groups = defaultdict(list)
    for term in sorted(entries, key=lambda s: s.lower()):
        refs = sorted(entries[term])
        links = ", ".join(f'<a href="#{a}">Ch&nbsp;{n}</a>' for (n, a) in refs)
        letter = term[0].upper() if term[:1].isalpha() else "#"
        groups[letter].append(f"<li>{H.escape(term)} &nbsp;{links}</li>")
    out = ['<div class="index">']
    for letter in sorted(groups):
        out.append(f'<div class="idx-let">{letter}</div><ul class="idx">{"".join(groups[letter])}</ul>')
    out.append("</div>")
    return "".join(out)


def build_manual(IM):
    parts = manual_parts(IM)
    chno = 0
    numbered = []
    for ptitle, pblurb, chapters in parts:
        pc = []
        for (title, intro, secs) in chapters:
            chno += 1
            pc.append((chno, title, intro, secs))
        numbered.append((ptitle, pblurb, pc))

    toc = []
    for ptitle, pblurb, pc in numbered:
        toc.append(f'<li class="part-h">{H.escape(ptitle)} · {H.escape(pblurb)}</li>')
        for (n, title, intro, secs) in pc:
            subs = "".join(f'<li><a href="#c{n}s{si}">{H.escape(h)}</a></li>'
                           for si, (h, _b) in enumerate(secs, 1))
            toc.append(f'<li class="ch"><span class="n">{n}</span>'
                       f'<a href="#c{n}">{H.escape(title)}</a><ul>{subs}</ul></li>')

    body = []
    for ptitle, pblurb, pc in numbered:
        body.append(f'<section class="part"><div class="pn">{H.escape(ptitle)}</div>'
                    f'<div class="pt">{H.escape(pblurb)}</div><div class="prule"></div></section>')
        for (n, title, intro, secs) in pc:
            body.append(f'<section class="chapter"><div class="chrule"><span class="cn">Chapter {n}</span>'
                        f'<h2 id="c{n}">{H.escape(title)}</h2></div>\n{intro}')
            for si, (h, b) in enumerate(secs, 1):
                body.append(f'<h3 id="c{n}s{si}">{H.escape(h)}</h3>\n{b}')
            body.append("</section>")

    toc.append('<li class="part-h">Index</li>')
    body.append('<section class="part"><div class="pn">Reference</div><div class="pt">Index</div><div class="prule"></div></section>')
    body.append(f'<section class="chapter"><div class="chrule"><span class="cn">Reference</span>'
                f'<h2 id="bookindex">Index</h2></div>{build_index(numbered)}</section>')

    doc = f"""<!DOCTYPE html><html lang="en-GB"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>just a… DIGITALartist — User Guide</title>
<style>{CSS}{COVER_CSS}{MANUAL_CSS}</style>
<div class="page">
{cover('User Guide')}
<header class="mast"><h1>DIGITALartist</h1><p>User Guide — the complete reference for
painting with wet, lit, textured paint.</p></header>
<nav class="contents"><h2 style="border:0;font-size:1.6rem">Contents</h2><ol class="booktoc">{''.join(toc)}</ol></nav>
{''.join(body)}
<footer style="color:var(--mute);font-size:.85rem;margin-top:3em;border-top:1px solid var(--line);padding-top:1em">
just a… DIGITALartist User Guide · generated {date.today().isoformat()} · in the spirit of ArtRage.</footer>
</div></html>"""
    (OUT / "manual.html").write_text(doc, encoding="utf-8")
    nch = sum(len(pc) for _, _, pc in numbered)
    print("wrote manual.html:", len(doc) // 1024, "KiB,", len(numbered), "parts,", nch, "chapters")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true",
                    help="just the Quick Start")
    args = ap.parse_args(_REAL_ARGS)
    if Image is None:
        sys.exit("Pillow required")
    IM = capture()
    shots = sum(1 for k in ("workspace", "pod_tools", "pod_colour", "pod_layers",
                            "pod_punch") if IM.get(k) is not None)
    demos = sum(1 for k, v in IM.items() if not k.startswith("_") and k != "shortcuts"
                and v is not None) - shots
    print(f"captured: {shots} window grab(s), {len(IM.get('_strips', []))} tool strip(s), "
          f"{len(IM.get('_dialogs', {}))} dialog(s), {demos} painted demo(s)")
    if not IM.get("shortcuts"):
        print("warning: the shortcut list could not be read from the app", file=sys.stderr)
    build_quickstart(IM)
    if not args.quick:
        build_manual(IM)
    try:
        _TMP.unlink()
    except OSError:
        pass


if __name__ == "__main__":
    main()
