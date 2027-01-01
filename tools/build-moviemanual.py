#!/usr/bin/env python3
"""Build MOVIEeditor's illustrated docs — a book-length User Guide and a Quick Start —
from the running app, matching the look of the other CREATORsuite manuals.

    python3 tools/build-moviemanual.py            # both docs (HTML)
    python3 tools/build-moviemanual.py --quick    # just the Quick Start

MOVIEeditor is built on QtMultimedia (a QMediaPlayer is created when the Main window
is constructed), so constructing the whole window offscreen can be slow or flaky. The
*picture* work is therefore done two ways:

  * The frame-renderers render_cg_frame() and render_mask_frame() are pure and
    GUI-free (they only need a QApplication, not widgets) — so every CG/gradient/shape
    clip demo and every mask demo is produced directly, with no window.

  * A SINGLE, timeout-guarded attempt grabs the live main window (and a couple of
    simple dialogs). If that construction hangs or raises, the guide degrades to the
    rendered demos and stays text-rich — it never blocks on a capture.

Images embed as data URIs, so each HTML file is self-contained.
Modelled on the depth of Serif's MoviePlus User Guide, describing *this* program's
real tools and features throughout. Accent and page CSS match the suite.
"""
from __future__ import annotations
import argparse, base64, html as H, importlib.util, io, os, signal, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "apps" / "movie" / "movie.py"
OUT = ROOT / "apps" / "movie"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# The shortcut chapter every guide now carries (JAN-740). Beside this file,
# so the import works wherever the generator is run from.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import guide_shortcuts                                             # noqa: E402
_REAL_ARGS = sys.argv[1:]
sys.argv = ["build-moviemanual"]

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QInputDialog  # noqa: E402
from PySide6.QtGui import QImage, QColor                                        # noqa: E402
from PySide6.QtCore import Qt                                                   # noqa: E402

app = QApplication.instance() or QApplication([])

# Silence modal message boxes so a driver call never blocks.
for _n in ("information", "warning", "critical", "question", "about"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: 0))
QInputDialog.getInt = staticmethod(lambda *a, **k: (0, False))
QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
QInputDialog.getDouble = staticmethod(lambda *a, **k: (0.0, False))
QInputDialog.getItem = staticmethod(lambda *a, **k: ("", False))

# Capture every QDialog the app opens offscreen, then reject so nothing is applied.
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
    spec = importlib.util.spec_from_file_location("movieeditor", APP)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ME = _load()

try:
    from PIL import Image
except Exception:
    Image = None

_TMP = ROOT / "tools" / "_tmp_mgrab.png"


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


# =================================================================== GUI-free demos
# render_cg_frame / render_mask_frame are pure (QImage only, no widgets) — safe offscreen.
def cg_img(cg, w=560, h=315):
    return _pil(ME.render_cg_frame(cg, w, h))


def mask_img(mask, w=420, h=236):
    return _pil(ME.render_mask_frame(mask, w, h))


def capture_demos():
    """Every picture that can be produced with no window: CG clips, masks, title cards."""
    IM = {}
    # --- CG (generated) clips: solid, gradient, shapes -----------------------
    IM["cg_solid"] = cg_img({"type": "solid", "color": "#2a7d6b"})
    IM["cg_grad_lin"] = cg_img({"type": "gradient", "color": "#5b8def",
                                "color2": "#101830", "angle": 90})
    IM["cg_grad_rad"] = cg_img({"type": "gradient", "color": "#f4c96b",
                                "color2": "#b2374b", "radial": True})
    shapes = []
    pal = ["#f4c96b", "#5b8def", "#49c5b6", "#e8556b", "#9b6bd8"]
    for i, (key, _lbl) in enumerate(ME.CG_SHAPES):
        shapes.append(cg_img({"type": "shape", "shape": key, "fill": pal[i % len(pal)],
                              "bg": "#15202b", "margin": 0.14}, 300, 200))
    IM["_cg_shapes"] = list(zip([k for k, _ in ME.CG_SHAPES],
                                [l for _, l in ME.CG_SHAPES], shapes))

    # --- clip reveal masks: shape (rect/ellipse), gradient wipe --------------
    IM["mask_ellipse"] = mask_img({"kind": "shape", "shape": "ellipse",
                                   "x": 0.18, "y": 0.12, "w": 0.64, "h": 0.76, "feather": 0.1})
    IM["mask_rect"] = mask_img({"kind": "shape", "shape": "rect",
                                "x": 0.15, "y": 0.2, "w": 0.7, "h": 0.6, "feather": 0.12})
    IM["mask_grad"] = mask_img({"kind": "gradient", "angle": 0, "feather": 0.3})
    return IM


# =================================================================== live window
def capture_window():
    """ONE timeout-guarded attempt at the live main window + a few simple dialogs.
    Returns a dict (possibly empty). Never raises."""
    IM: dict = {}

    def build():
        w = ME.Main()
        w.setAttribute(Qt.WA_DontShowOnScreen, True)
        w.resize(1240, 820)
        w.show()
        for _ in range(18):
            app.processEvents()
        return w

    w = _with_timeout(40, build)
    if w is None:
        return IM
    try:
        IM["workspace"] = _grab(w)
    except Exception as e:
        print("workspace grab failed:", e)

    # The keys the app itself answers to, for the guide's shortcut chapter
    # (JAN-740). Read off the live window, so a key that changes in the app
    # changes in the guide at the next build and one that only ever existed in
    # the guide cannot exist at all.
    IM["shortcuts"] = guide_shortcuts.collect(w)

    # The Storyboard view (swap the timeline for it, grab, swap back).
    try:
        w.set_storyboard(True)
        for _ in range(8):
            app.processEvents()
        IM["storyboard"] = _grab(w)
        w.set_storyboard(False)
        for _ in range(4):
            app.processEvents()
    except Exception as e:
        print("storyboard grab failed:", e)

    # Dialogs driven through the real commands; _cap_exec stores each by title.
    def drive(fn, *a):
        _with_timeout(20, lambda: (fn(*a), [app.processEvents() for _ in range(6)]))

    drive(w.quickmovie_wizard)       # 'QuickMovie'
    drive(w.add_title)               # adds a title clip (no dialog) — seeds one for ClipDialog
    drive(w.project_settings)        # 'Project settings'
    drive(w.export_movie)            # 'Export movie'

    # Try the ClipDialog on the title we just added (if any).
    try:
        for t in w.proj["tracks"]:
            if t["clips"]:
                c = t["clips"][0]
                _with_timeout(20, lambda: w.edit_clip(t["id"], c["id"]))
                break
    except Exception as e:
        print("clip dialog drive failed:", e)

    IM["_dialogs"] = dict(DGRABS)
    try:
        w.close()
    except Exception:
        pass
    return IM


def capture(full=True):
    IM = capture_demos()
    IM.update(capture_window())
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
    return f'<figure class="f{c}"><img src="{uri}" alt="{H.escape(cap)}"><figcaption>{cap}</figcaption></figure>'


def proc(title, *steps, intro=""):
    lis = "".join(f"<li>{s}</li>" for s in steps)
    pre = f"<p>{intro}</p>" if intro else ""
    return f'<div class="proc"><p class="proc-h">To {title}</p>{pre}<ol class="steps">{lis}</ol></div>'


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


# lists built live from the app's own tables, so the manual can never drift from the code
def _transitions_tbl():
    rows = [(H.escape(lbl), f"<code>{H.escape(k)}</code>") for k, lbl in ME.TRANSITIONS]
    return _tbl(["Transition", "Internal name"], rows)


def _effects_tbl():
    rows = [(H.escape(lbl), f"<code>{H.escape(frag) if frag else '—'}</code>")
            for k, lbl, frag in ME.EFFECTS if k != "none"]
    return _tbl(["One-click effect", "What it does (ffmpeg filter)"], rows)


def _param_fx_tbl():
    desc = {
        "levels": "Black / white input points, gamma and output range — exactly like a Levels dialog.",
        "curves": "A tone curve — type control points, or pick a preset (vintage, cross process, strong contrast…).",
        "channelmix": "Mix each output channel (R/G/B) from any combination of the input channels.",
        "temperature": "Shift colour temperature in kelvin, plus a green/magenta tint — a white-balance control.",
    }
    rows = [(H.escape(lbl), desc.get(k, "")) for k, lbl in ME.PARAM_EFFECTS]
    return _tbl(["Colour-correction effect", "What it controls"], rows)


def _blend_tbl():
    rows = [(H.escape(b),) for b in ME.BLEND_MODES]
    cells = ", ".join(f"<code>{H.escape(b)}</code>" for b in ME.BLEND_MODES)
    return f"<p>{cells}</p>"


def _title_styles_tbl():
    rows = [(H.escape(lbl),
             f"{spec['size']} px {spec['font']}, "
             f"{'bold ' if spec.get('bold') else ''}{'italic ' if spec.get('italic') else ''}"
             f"{H.escape(spec['color'])}, {spec['x']}/{spec['y']}"
             f"{', outlined' if spec.get('outline') else ''}{', boxed' if spec.get('box') else ''}")
            for k, lbl, spec in ME.TITLE_STYLES]
    return _tbl(["Title style", "Look"], rows)


def _anim_tbl():
    rows = [(H.escape(lbl),) for k, lbl in ME.TEXT_ANIMS if k != "none"]
    cells = ", ".join(f"{H.escape(lbl)}" for k, lbl in ME.TEXT_ANIMS if k != "none")
    return f"<p>{cells}.</p>"


def _presets_tbl():
    rows = []
    for k, lbl, h, sq in ME.EXPORT_PRESETS:
        ext, _args = ME.export_args(k, 20)
        size = (f"forced {h}p" + (" square" if sq else "")) if h else "your project size"
        rows.append((H.escape(lbl), f"<code>{ext}</code>", size))
    return _tbl(["Export preset", "File", "Frame size"], rows)


def _formats_tbl():
    """What Import media accepts, read off the app's own extension lists so the manual
    cannot claim a format the dialog does not offer."""
    def exts(group):
        return ", ".join(e[1:].upper() for e in group)
    return _tbl(["You can import", "Extensions"], [
        ("Video", f"<code>{exts(ME.VIDEO_EXTS)}</code>"),
        ("Pictures", f"<code>{exts(ME.IMAGE_EXTS)}</code>"),
        ("Audio", f"<code>{exts(ME.AUDIO_EXTS)}</code>"),
    ])


def _kf_tbl():
    rows = []
    for p in ("opacity", "pip_x", "pip_y", "pip_scale", "volume", "kb_zoom"):
        lbl, lo, hi, _st, _d = ME.KF_META[p]
        rows.append((H.escape(lbl), f"{lo} – {hi}"))
    return _tbl(["Animatable property", "Range"], rows)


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

    parts = []

    # ============================================================ PART I — basics
    ch = []
    ch.append(("Welcome to MOVIEeditor", "<p class='lede'>MOVIEeditor is a timeline "
        "video editor in the tradition of Serif's <b>MoviePlus</b>. You lay photos, "
        "video and audio out along a timeline, trim and arrange them, drop titles, "
        "transitions and effects on top, preview the result, and export a finished "
        "movie file.</p>", [
      ("What MOVIEeditor is for", f"""
<p>Build a film from your own clips: a holiday montage, a product demo, a talking-head
video with lower-thirds, a photo slideshow with music. Everything is <b>non-destructive</b>
— your source files are never changed; the project just remembers how to assemble them.</p>
{f('workspace', 'The MOVIEeditor workspace: the preview on top, the media bin to the side, and the multi-track timeline below.')}
{note('MOVIEeditor renders with <b>ffmpeg</b> under the hood, so it reads and writes the formats ffmpeg supports. If export complains that ffmpeg is missing, install it from your package manager.')}"""),
      ("The workspace", f"""
<p>The window has four areas: the <b>video preview</b> with its transport controls, the
<b>media bin</b> that lists everything you have imported, the <b>timeline</b> with its
stacked tracks, and the menus and toolbar across the top. The preview mirrors whatever is
under the <b>playhead</b> — the vertical line you drag along the timeline.</p>"""),
      ("Light, dark and glass", f"""
<p>MOVIEeditor follows the desktop's own light or dark scheme. <b>View ▸ Appearance</b>, or
the ◐ button at the right-hand end of the menu bar, overrides it with <b>Light</b> or
<b>Dark</b>, or goes back to <b>Follow desktop</b>.</p>
<p>Below those three is <b>Glass</b>. With it ticked, the menu bar, the toolbars, the panels
and the status bar become see-through, and the desktop frosts the wallpaper behind them, in
light or dark glass to match. The video preview and the clips on the timeline stay solid. Dialogs stay solid. Menus, right-click menus, drop-down lists and tooltips are glass too when the desktop
frosts pop-up menus as well (on Hyprland, <code>decoration:blur:popups</code>); where it does not, and on
Windows, they keep the solid look. The window opens already glass: MOVIEeditor remembers what the
desktop said last time, and still asks it every time it opens. Glass is off
until you tick it.</p>
<p>The frost comes from the desktop, not from the app, so glass needs a desktop that frosts
windows: Hyprland with frost allowed for this app, or Windows 11 version 22H2 or later with
<b>Settings ▸ Personalisation ▸ Colours ▸ Transparency effects</b> on. Anywhere else
<b>Glass</b> is greyed out, the reason is written under it, and the window stays solid. If the
desktop stops frosting while the app is open, the window turns solid by itself.</p>
{note('Text on glass is kept readable: the app looks at your wallpaper and makes the glass more solid where a light or busy wallpaper would make the text hard to read. Switching Glass on takes effect the next time the app is opened; switching it off takes effect at once.')}"""),
      ("A project and its tracks", f"""
<p>A new project starts with three tracks, top to bottom: an <b>Overlay</b> video track
(<code>V2</code>), a main <b>Video</b> track (<code>V1</code>), and an <b>Audio</b> track
(<code>A1</code>). Video tracks composite from the top down — whatever sits on
<code>V2</code> is drawn over <code>V1</code>. You can add more tracks at any time from the
<b>Timeline</b> menu.</p>
<p>The project itself has a frame size, frame rate and the track list. The default is
1280&times;720 at 30&nbsp;fps; change it under <b>Timeline ▸ Project settings…</b>.</p>
{fig(dlg('Project settings'), 'Project settings — frame width, height and frame rate.')}"""),
      ("Saving and opening projects", f"""
<p>A project saves as a single <code>{ME.EXT}</code> file (it stores clip references and
settings, not the media itself). Use <b>File ▸ Save</b> ({K('Ctrl')}+{K('S')}),
<b>Save As…</b> ({K('Ctrl')}+{K('Shift')}+{K('S')}) and <b>Open…</b>
({K('Ctrl')}+{K('O')}).</p>
{proc('start a new project',
  f"Choose <b>File ▸ New</b> ({K('Ctrl')}+{K('N')}) for a blank three-track project.",
  f"Or import media straight away ({K('Ctrl')}+{K('I')}) and drag it onto the timeline.",
  f"Save it with <b>File ▸ Save</b> ({K('Ctrl')}+{K('S')}).")}"""),
      ("Opening a Serif MoviePlus project", f"""
<p>MOVIEeditor opens a Serif <b>MoviePlus</b> project &mdash; a <code>.mvp</code> file
&mdash; on its timeline: the tracks in their order, every cut with its trim, the
cross-fades, and the titles with the words, font and size you typed. Use
<b>File ▸ Open MoviePlus project…</b>, or <b>File ▸ Open…</b> and pick the
<code>.mvp</code>, or open one from your file manager.</p>
<p>It opens as an <i>untitled</i> project. Nothing is written back to the
<code>.mvp</code>: saving asks for a new <code>{ME.EXT}</code> file, so the original
project stays exactly as MoviePlus left it.</p>
<p><b>A MoviePlus project holds no media.</b> It is a record of an edit, and every clip
in it is a <i>path</i> to a file somewhere else. Where that file is no longer on this
machine, MOVIEeditor puts a <b>named gap</b> on the track instead &mdash; a hatched clip,
in the right place and of the right length, labelled with the name of the file that is
missing. Hover it to see where MoviePlus had it. The edit is all there and you can see
its shape; only the pictures and sound are absent, and the project still exports.</p>
{proc('bring the missing clips back',
  "Plug in or mount the disk the media is on.",
  "Choose <b>File ▸ Relink missing media…</b>.",
  "Point at the folder &mdash; or the whole drive &mdash; to look in. Everything inside "
  "it is searched, so the closer you can point, the quicker it is.",
  "Clips it finds stop being gaps. The folder is remembered, so the next project you "
  "open looks there first.")}""")]))

    ch.append(("Bringing in Media", "<p class='lede'>Everything starts in the media bin.</p>", [
      ("Importing", f"""
<p>Choose <b>File ▸ Import media…</b> ({K('Ctrl')}+{K('I')}), or use the toolbar's
<b>Import media</b> button, and pick one or more photos, video files or audio files. Each
import appears in the <b>media bin</b> with a thumbnail; MOVIEeditor probes it with ffprobe
to learn its duration and size.</p>
{proc('add a clip to the timeline',
  "Import the media so it appears in the bin.",
  "Drag a bin item onto a track — a video or image goes on a video track, audio onto the audio track.",
  "Drop it where you want it to start; it snaps to the playhead and to neighbouring clips.")}
{tip('Images come in at a default length of four seconds — change any clip’s length later with the Trim dialog.')}"""),
      ("Which formats, and the one thing you will never be asked for", f"""
<p><b>Every format works out of the box — no key, no unlock, no activation, ever.</b>
MOVIEeditor reads and writes through <b>ffmpeg</b>, which is installed alongside it, and
nothing is held back behind a licence check or a download. There is no server to ask and
the app never looks for one.</p>
{_formats_tbl()}
{note('MoviePlus put H.264, AAC, MP4, MTS, MOV and AVI behind a feature-unlock server, and '
      'that server no longer exists — which is why people holding a valid paid licence for it '
      'can no longer import footage from their own phones. That cannot happen here.')}
{tip('Camcorder footage needs no conversion first: point Import media at the AVCHD card and '
     'the <code>.MTS</code> files in its STREAM folder are listed like anything else.')}"""),
      ("Generated clips — no media needed", f"""
<p>Not every clip comes from a file. From the <b>Timeline</b> menu you can add:</p>
<ul>
<li><b>Add title…</b> — a text card (covered in <i>Titles and Credits</i>).</li>
<li><b>Add colour clip…</b> — a solid-colour background or leader.</li>
<li><b>Add shape / gradient…</b> — a generated <b>CG clip</b> (covered next).</li>
<li><b>Record narration…</b> — capture a voice-over straight onto the audio track.</li>
</ul>
{fig(dlg('Record narration'), 'The narration recorder lays a voice-over onto the audio track.')}""")]))

    parts.append(("Part I", "Getting Started", ch))

    # ============================================================ PART II — timeline
    ch = []
    ch.append(("Working on the Timeline", "<p class='lede'>The timeline is where a film "
        "is built: arrange, trim, split and ripple your clips.</p>", [
      ("Moving the playhead and previewing", f"""
<p>Click or drag in the time ruler to move the <b>playhead</b>; the preview follows. Press
<b>Space</b> to play. Because rendering a full composite live is expensive, MOVIEeditor
builds a <b>cached preview</b> — see <i>The Scrubbable Preview</i>.</p>"""),
      ("Selecting, moving and trimming clips", f"""
<p>Click a clip to select it; drag it to slide it along its track. Drag a clip's left or
right edge to <b>trim</b> it visually. For exact numbers, open the <b>Trim</b> dialog.</p>
{proc('trim a clip precisely',
  f"Select the clip and choose <b>Edit ▸ Trim clip (In / Duration)…</b> ({K('Ctrl')}+{K('T')}), or right-click ▸ <b>Trim (set In / Duration)…</b>.",
  "Set the <b>In point</b> (how far into the source to start) and the <b>Duration</b> shown on the timeline.",
  "Click OK — the edit is non-destructive, so you can widen the trim again later.")}
{fig(dlg('Trim — Title', 'Trim — Your title here'), 'The Trim dialog sets the In point and visible duration numerically.')}"""),
      ("Splitting", f"""
<p>Put the playhead where you want the cut and choose <b>Edit ▸ Split at playhead</b>
({K('Ctrl')}+{K('K')}), or press <b>S</b> with a clip selected, or right-click ▸
<b>Split at playhead</b>. The clip becomes two independently editable clips.</p>"""),
      ("Deleting: leave a gap or ripple", f"""
<p>There are two ways to remove a clip:</p>
<ul>
<li><b>Delete clip (leave gap)</b> ({K('Del')}) removes it but leaves the hole, so later
clips stay put on the timeline.</li>
<li><b>Ripple delete (close gap)</b> ({K('Shift')}+{K('Del')}) removes it <i>and</i> pulls
every later clip on that track leftward to close the gap.</li>
</ul>
<p>A <b>ripple insert</b> does the opposite — dropping a clip in pushes the later clips
right to make room. Both live on the <b>Edit</b> menu and the clip right-click menu.</p>
{caution('A ripple edit only shifts clips on the <i>same track</i>. Clips on other tracks keep their own timing, so check your overlays still line up after a big ripple.')}"""),
      ("Undo and redo", f"""
<p>Every edit is undoable: <b>Edit ▸ Undo</b> ({K('Ctrl')}+{K('Z')}) and
<b>Edit ▸ Redo</b> ({K('Ctrl')}+{K('Y')}).</p>""")]))

    ch.append(("The Scrubbable Preview", "", [
      ("How the cached preview works", f"""
<p>Compositing many tracks with effects in real time is slow, so MOVIEeditor renders a
<b>cached preview</b> with ffmpeg and plays that back — letting you scrub smoothly through
the result instead of waiting on a live composite.</p>
{proc('preview your movie',
  f"Choose <b>Timeline ▸ Build &amp; play preview</b> ({K('F5')}) to render and play the current cut.",
  "Scrub the playhead to jump around the cached preview.",
  f"After a change, <b>Timeline ▸ Refresh preview (force re-render)</b> ({K('Shift')}+{K('F5')}) rebuilds it.")}
{note('The preview is rendered at a reduced size for speed; the final <b>export</b> is always full quality.')}""")]))

    parts.append(("Part II", "Editing", ch))

    # ============================================================ PART III — picture
    ch = []
    ch.append(("Transitions", "<p class='lede'>Transitions smooth the join between one "
        "clip and the next.</p>", [
      ("Applying a transition", f"""
<p>Right-click a clip and open the <b>Transition (into clip)</b> submenu, then pick a style.
The transition plays over the start of that clip, blending it with whatever ran before.</p>
{proc('add a crossfade',
  "Right-click the second clip.",
  "Choose <b>Transition (into clip) ▸ Dissolve</b>.",
  "Preview — the two clips now cross-fade. Adjust the transition length in the clip’s properties.")}"""),
      ("The transition catalogue", f"""
<p>MOVIEeditor offers {len(ME.TRANSITIONS)} transitions, from a plain cut to wipes, slides
and shaped reveals:</p>
{_transitions_tbl()}""")]))

    ch.append(("Titles and Credits", "<p class='lede'>Text on screen: titles, captions, "
        "lower-thirds and rolling credits.</p>", [
      ("Adding a title", f"""
<p>Choose <b>Timeline ▸ Add title…</b> to drop a text card onto the timeline, then
double-click it (or right-click ▸ <b>Edit title…</b>) to open its properties. Type your
text and set the font, size, colour, background, alignment, bold/italic, outline and an
optional box behind the text.</p>"""),
      ("Title styles", f"""
<p>A <b>style preset</b> sets the whole look in one click. The preset only touches the
appearance — it leaves your text, animation and scroll settings alone:</p>
{_title_styles_tbl()}"""),
      ("Animations", f"""
<p>A title can animate on and (optionally) off. Pick a single animation for <b>both</b>
ends, or set a separate <b>Animate in</b> and <b>Animate out</b>. The vocabulary includes:</p>
{_anim_tbl()}
{tip('Typewriter reveals the text letter by letter; Lower Third plus a “Slide in from left” makes a classic news-style caption.')}"""),
      ("Rolling and crawling credits", f"""
<p>Set a title's <b>Scroll</b> mode to turn it into moving credits:</p>
<ul>
<li><b>Roll (bottom → top credits)</b> — the classic end-of-film credit roll.</li>
<li><b>Crawl (right → left)</b> — a ticker that slides across the bottom.</li>
</ul>
<p>Give the scroll a long enough clip duration that the text has time to pass through, and
set the scroll speed to taste.</p>""")]))

    ch.append(("Motion: Ken Burns and Picture-in-Picture", "", [
      ("Ken Burns pan &amp; zoom", f"""
<p>A still photo need not sit still. Right-click an image clip and tick <b>Ken Burns
(pan &amp; zoom)</b> to give it a slow drift and zoom, so a slideshow feels alive. Fine-tune
the zoom amount and direction in the clip's properties, or <b>keyframe</b> the
<b>Ken Burns zoom</b> for a custom move (see <i>Keyframe Animation</i>).</p>"""),
      ("Picture-in-picture", f"""
<p>Put a clip on the <b>Overlay</b> track and give it a <b>PiP</b> transform — a position and
a scale — and it plays as a small inset over the main video, like a webcam corner or a
reaction shot. Position and size can be keyframed so the inset glides across the frame.</p>
{proc('make a picture-in-picture inset',
  "Drag the inset clip onto the <b>Overlay</b> (V2) track, above the main clip.",
  "Open its properties and set a <b>PiP</b> scale (e.g. 0.3) and an x/y position.",
  "Optionally keyframe <b>PiP x/y/size</b> so the inset moves.")}""")]))

    ch.append(("Chroma Key and Compositing", "", [
      ("Chroma key (green screen)", f"""
<p>Shoot a subject against a solid colour, drop the clip on the Overlay track, and turn on
<b>chroma key</b> in its properties to knock out that colour — leaving the subject floating
over whatever is below. Pick the key colour and tune the similarity/blend so the edges stay
clean.</p>"""),
      ("Multi-track compositing", f"""
<p>Video tracks composite from the top down. Each clip on an upper track has an
<b>opacity</b> and a <b>blend mode</b>, so you can dissolve layers together or blend them
for light-leak and double-exposure looks. The blend modes are:</p>
{_blend_tbl()}
{note('Opacity can be animated with keyframes, so a layer can fade in and out independently of any transition.')}"""),
      ("Clip masks", f"""
<p>A <b>mask</b> reveals only part of an overlay clip. Open a clip's mask settings and choose
a mask kind:</p>
<ul>
<li><b>Shape (rect / ellipse)</b> — reveal through a rectangle or oval, with a soft
<b>feather</b> edge and adjustable position/size.</li>
<li><b>Linear gradient wipe</b> — reveal across a gradient at any angle, for a soft edge
blend between layers.</li>
<li><b>Luma (clip brightness)</b> — use the clip's own brightness as the mask, so bright
areas show and dark areas hide.</li>
</ul>
<div class="catgrid">
<div class="cat-card">{f('mask_ellipse', 'A feathered ellipse mask — white reveals, black hides.')}</div>
<div class="cat-card">{f('mask_rect', 'A feathered rectangle mask.')}</div>
<div class="cat-card">{f('mask_grad', 'A linear gradient wipe mask.')}</div>
</div>""")]))

    ch.append(("CG Clips — Colour, Gradient and Shapes", "<p class='lede'>Generated clips "
        "need no media file: a solid colour, a gradient, or a QuickShape.</p>", [
      ("Adding a CG clip", f"""
<p>Choose <b>Timeline ▸ Add colour clip…</b> for a plain background, or <b>Add shape /
gradient…</b> for the full generator. In the <b>Shape / Gradient clip</b> dialog pick a
type — {", ".join(H.escape(l) for _k, l in ME.CG_TYPES)} — then set its colours.</p>
<div class="catgrid">
<div class="cat-card">{f('cg_solid', 'A solid colour clip — a leader or background.')}</div>
<div class="cat-card">{f('cg_grad_lin', 'A linear gradient.')}</div>
<div class="cat-card">{f('cg_grad_rad', 'A radial gradient.')}</div>
</div>"""),
      ("Shapes", f"""
<p>A shape CG clip draws one of five shapes on a chosen background — or on
<b>transparency</b>, so it can sit as an overlay element over the video below:</p>
<div class="catgrid assets">
{''.join(f'<div class="cat-card">{fig(im, H.escape(lbl))}</div>' for _k, lbl, im in IM.get('_cg_shapes', []))}
</div>
{tip('Leave the shape’s background empty to make it transparent, then stack it on the Overlay track as a graphic badge or wipe element.')}""")]))

    parts.append(("Part III", "Transitions, Titles & Effects", ch))

    # ============================================================ PART IV — effects
    ch = []
    ch.append(("Colour Correction and Effects", "<p class='lede'>Every clip carries a "
        "stackable list of effects.</p>", [
      ("The effect stack", f"""
<p>A clip's effects are an ordered <b>stack</b> — each one is applied in turn, so you can,
say, white-balance first and then push contrast. Add, remove and reorder entries in the
clip's effect list.</p>"""),
      ("One-click looks", f"""
<p>The quick presets are a single click each:</p>
{_effects_tbl()}"""),
      ("Colour-correction effects", f"""
<p>For precise grading, the parametric effects give you proper controls:</p>
{_param_fx_tbl()}
{caution('Curves accepts either a preset or hand-typed control points; the points grammar only allows digits, dots and slashes, so a project file can never smuggle a filter command through it.')}""")]))

    ch.append(("Speed, Reverse and Freeze", "", [
      ("Changing speed", f"""
<p>Each clip has a <b>speed</b> multiplier — below 1 for slow motion, above 1 for
fast-forward. Audio is pitch-corrected (time-stretched) to match, however extreme the
change.</p>"""),
      ("Reverse and freeze-frame", f"""
<p>Tick <b>reverse</b> to play a clip backwards. Set a <b>freeze</b> hold to pin the last
frame on screen for an extra few seconds — handy for ending on a held shot or buying time
under a title.</p>""")]))

    ch.append(("Audio", "<p class='lede'>Levels, pan, fades, effects and automatic "
        "ducking.</p>", [
      ("Levels, pan and fades", f"""
<p>Every clip with sound has a <b>volume</b> and <b>pan</b>, plus <b>fade in</b> and
<b>fade out</b> times. Volume can be <b>keyframed</b> for a manual fade curve.</p>"""),
      ("Audio effects", f"""
<p>Like video, audio carries a stackable effect list. The available effects are bass and
treble shelves, high-pass and low-pass filters, an echo, a compressor, a multi-band
equaliser and a tempo change — each with numeric, clamped controls.</p>"""),
      ("Automatic ducking", f"""
<p>Turn on <b>ducking</b> and nominate a <b>key track</b> (usually your narration): whenever
the voice plays, the music and other audio are automatically pushed down underneath it, then
brought back up in the gaps. You set how far it ducks and the threshold at which it kicks
in.</p>
{tip('Record a voice-over with <b>Timeline ▸ Record narration…</b>, point ducking at that track, and the music mixes itself under your voice.')}""")]))

    ch.append(("Keyframe Animation", "<p class='lede'>Animate a property over time with "
        "an envelope of keyframes.</p>", [
      ("The keyframe editor", f"""
<p>Open a clip's <b>Keyframes</b> dialog, pick a property, and add rows of
<i>(time, value, ease)</i>. Between two keyframes the value is interpolated; the <b>ease</b>
chooses how — <code>linear</code> (straight), <code>hold</code> (step at the next keyframe)
or <code>smooth</code> (ease in and out).</p>
{fig(dlg('Keyframes — Your title here', 'Keyframes — Title'), 'The keyframe editor: a table of (time, value, ease) rows per property.')}"""),
      ("What you can animate", f"""
<p>Which properties are available depends on the clip, but the full set is:</p>
{_kf_tbl()}
{note('A property needs at least two keyframes to animate; with one or none it simply keeps its fixed value.')}""")]))

    parts.append(("Part IV", "Effects, Audio & Animation", ch))

    # ============================================================ PART V — assemble/output
    ch = []
    ch.append(("Markers, Chapters and the Storyboard", "", [
      ("Markers and chapters", f"""
<p>Drop a <b>marker</b> at the playhead with <b>Timeline ▸ Add marker at playhead</b>
({K('M')}) to flag a spot. Open <b>Timeline ▸ Markers &amp; chapters…</b> to name them and
promote them to <b>chapters</b>; <b>Clear markers</b> wipes them all.</p>
{fig(dlg('Markers & chapters'), 'Name markers and turn them into chapters.')}"""),
      ("The Storyboard view", f"""
<p>Press <b>Ctrl+B</b> (or <b>View ▸ Storyboard</b>, or the <b>Storyboard</b> toolbar button)
to swap the timeline for a <b>storyboard</b> — a left-to-right strip of cards, one per clip
on the base video track, each showing its thumbnail and length. It is the fastest way to see
and reorder the shape of your film before fine-tuning on the timeline.</p>
{f('storyboard', 'The Storyboard view: each base-track clip as a card.')}""")]))

    ch.append(("QuickMovie", "<p class='lede'>One wizard, one finished timeline.</p>", [
      ("Making a movie in one step", f"""
<p><b>File ▸ QuickMovie…</b> assembles a whole timeline for you: choose some media, type a
title, pick a <b>theme</b>, and MOVIEeditor lays out an intro card, your clips with
transitions (and Ken Burns on photos), and an outro card.</p>
{fig(dlg('QuickMovie'), 'The QuickMovie wizard: media, a title and a theme.')}"""),
      ("The themes", f"""
{_tbl(["Theme", "What it does"], [(H.escape(l), H.escape(d)) for _k, l, d, _s in ME.QUICKMOVIE_THEMES])}
{tip('QuickMovie builds a normal timeline — everything it made is yours to trim, restyle and extend afterwards.')}""")]))

    ch.append(("Exporting", "<p class='lede'>Render your movie to a file — or grab a "
        "single frame.</p>", [
      ("Export presets and formats", f"""
<p>Choose <b>File ▸ Export movie…</b> ({K('Ctrl')}+{K('E')}), or the toolbar's
<b>Export MP4</b> button. Pick a <b>preset</b> and a quality (the <b>CRF</b> — lower is
higher quality for the CRF presets). The presets are:</p>
{_presets_tbl()}
{fig(dlg('Export movie'), 'The Export dialog: preset, size and quality.')}"""),
      ("Saving a single frame", f"""
<p><b>File ▸ Save frame as image…</b> ({K('Ctrl')}+{K('Shift')}+{K('F')}) writes the frame
under the playhead as a still picture — a quick way to pull a poster image or a thumbnail
out of the edit.</p>"""),
      ("Export in practice", f"""
{proc('export a finished movie',
  "Position the playhead and preview the whole cut one more time.",
  f"Choose <b>File ▸ Export movie…</b> ({K('Ctrl')}+{K('E')}).",
  "Pick a preset — MP4 for general use, YouTube 1080p or Instagram square for those platforms.",
  "Set the quality (CRF) and click OK; a progress dialog shows the render.")}
{note('Export always renders at full quality from the source files, regardless of the reduced-size preview.')}""")]))

    parts.append(("Part V", "Assembling & Delivering", ch))

    # ============================================================ PART VI — reference
    ch = []
    ch.append(("Menu and Keyboard Reference", "<p class='lede'>Every command, at a "
        "glance.</p>", [
      ("File menu", _tbl(["Command", "Shortcut"], [
        ("New", K("Ctrl") + "+" + K("N")),
        ("Open…", K("Ctrl") + "+" + K("O")),
        ("Open MoviePlus project…", "—"),
        ("Relink missing media…", "—"),
        ("Save", K("Ctrl") + "+" + K("S")),
        ("Save As…", K("Ctrl") + "+" + K("Shift") + "+" + K("S")),
        ("QuickMovie…", "—"),
        ("Import media…", K("Ctrl") + "+" + K("I")),
        ("Export movie…", K("Ctrl") + "+" + K("E")),
        ("Save frame as image…", K("Ctrl") + "+" + K("Shift") + "+" + K("F")),
        ("Quit", K("Ctrl") + "+" + K("Q")),
      ])),
      ("Edit menu", _tbl(["Command", "Shortcut"], [
        ("Undo", K("Ctrl") + "+" + K("Z")),
        ("Redo", K("Ctrl") + "+" + K("Y")),
        ("Split at playhead", K("Ctrl") + "+" + K("K")),
        ("Trim clip (In / Duration)…", K("Ctrl") + "+" + K("T")),
        ("Delete clip (leave gap)", K("Del")),
        ("Ripple delete (close gap)", K("Shift") + "+" + K("Del")),
        ("Ripple insert (push later clips)", "toggle"),
        ("Clip properties…", "—"),
      ])),
      ("View and Timeline menus", _tbl(["Command", "Shortcut"], [
        ("View ▸ Storyboard", K("Ctrl") + "+" + K("B")),
        ("Timeline ▸ Add title…", "—"),
        ("Timeline ▸ Add colour clip…", "—"),
        ("Timeline ▸ Add shape / gradient…", "—"),
        ("Timeline ▸ Record narration…", "—"),
        ("Timeline ▸ Add video track", "—"),
        ("Timeline ▸ Add video/audio track", "—"),
        ("Timeline ▸ Add marker at playhead", K("M")),
        ("Timeline ▸ Markers &amp; chapters…", "—"),
        ("Timeline ▸ Build &amp; play preview", K("F5")),
        ("Timeline ▸ Refresh preview (force re-render)", K("Shift") + "+" + K("F5")),
        ("Timeline ▸ Project settings…", "—"),
      ])),
      ("Clip right-click menu", """
<p>Right-click a clip for: <b>Trim (set In / Duration)…</b>, <b>Split at playhead</b>,
<b>Delete clip (leave gap)</b>, <b>Ripple delete (close gap)</b>, the
<b>Transition (into clip)</b> submenu, <b>Properties…</b>, and — on images —
<b>Ken Burns (pan &amp; zoom)</b> and <b>Edit title…</b> on titles.</p>""")]))

    ch.append(("Troubleshooting", "<p class='lede'>Quick answers to common snags.</p>", [
      ("Common questions", f"""<dl class="gloss">
<dt>Export says ffmpeg is missing.</dt><dd>MOVIEeditor renders through <b>ffmpeg</b>. Install it with your package manager (e.g. <code>pacman -S ffmpeg</code>) and try again.</dd>
<dt>My overlay clip hides the one below it.</dt><dd>That is compositing working as intended — upper tracks draw over lower ones. Lower the clip's <b>opacity</b>, give it a <b>blend mode</b>, add a <b>mask</b>, or shrink it with <b>PiP</b>.</dd>
<dt>My green-screen edges look ragged.</dt><dd>Adjust the chroma key's similarity and blend so just the key colour is removed. A clean, evenly-lit background keys best.</dd>
<dt>The preview looks soft.</dt><dd>The cached preview is rendered small for speed. The exported file renders at full project size.</dd>
<dt>My credits get cut off.</dt><dd>A rolling/crawling title needs a clip long enough for all the text to pass through — extend the clip's duration or raise the scroll speed.</dd>
<dt>A ripple edit moved the wrong clips.</dt><dd>Ripple only shifts clips on the <i>same track</i>. Overlays and audio on other tracks keep their own timing.</dd>
</dl>""")]))

    # The app's own keys, collected from the live window in capture() and
    # rendered here, so the guide answers Jan's "add keyboard shortcuts in all
    # help bits" with the real list rather than a typed one (JAN-740).
    ch.append(guide_shortcuts.chapter(IM.get("shortcuts"), K))

    parts.append(("Part VI", "Reference", ch))
    return parts


# ------------------------------------------------------------------- quickstart
def quickstart_sections(IM):
    def f(k, cap, cls=""):
        return fig(IM.get(k), cap, cls)

    D = IM.get("_dialogs", {})

    def dlg(*names):
        for n in names:
            if n in D:
                return D[n]
        return None

    S = []
    S.append(("Welcome to MOVIEeditor", f"""
<p class="lede">MOVIEeditor is a <b>timeline video editor</b>: you arrange photos, video and
audio along a timeline, add titles, transitions and effects, preview, and export a finished
movie. It works in the tradition of Serif's <b>MoviePlus</b>.</p>
<p>This Quick Start makes your first movie in five steps. For every tool, worked projects and
a full reference, open the <b>User Guide</b> (<b>Help ▸ User Guide</b>).</p>
{f('workspace', 'The MOVIEeditor workspace — preview, media bin and multi-track timeline.')}"""))
    S.append(("Step 1 — Import your clips", f"""
<p>Choose <b>File ▸ Import media…</b> ({K('Ctrl')}+{K('I')}) and pick some photos, video
clips and a music track. Each one lands in the <b>media bin</b> with a thumbnail.</p>
{tip('No footage to hand? <b>File ▸ QuickMovie…</b> will build a whole timeline from a folder of photos in one step — then you can tweak it.')}"""))
    S.append(("Step 2 — Lay out the timeline", f"""
<p>Drag clips from the bin onto the tracks: pictures and video onto the <b>Video</b> track,
music onto the <b>Audio</b> track. Drag a clip to slide it, or drag its edges to trim. Split
a clip at the playhead with {K('Ctrl')}+{K('K')}, and remove one with {K('Del')} (or
{K('Shift')}+{K('Del')} to close the gap).</p>"""))
    S.append(("Step 3 — Add titles and transitions", f"""
<p>Add a title card with <b>Timeline ▸ Add title…</b>, then double-click it to type your
text and pick a style. Right-click a clip and choose a <b>Transition (into clip)</b> — a
<b>Dissolve</b> is the classic crossfade.</p>
<div class="catgrid">
<div class="cat-card">{f('cg_grad_lin', 'A gradient background clip for a title.')}</div>
<div class="cat-card">{f('mask_ellipse', 'Overlay clips can be revealed through masks.')}</div>
</div>"""))
    S.append(("Step 4 — Polish: effects, Ken Burns and audio", f"""
<p>Select a clip and give it an <b>effect</b> (black &amp; white, warm, a Levels or Curves
grade). Tick <b>Ken Burns</b> on a photo so it drifts and zooms. Set each audio clip's
<b>volume</b> and <b>fades</b>, and turn on <b>ducking</b> so music sits under a voice-over.</p>"""))
    S.append(("Step 5 — Preview and export", f"""
<p>Press {K('F5')} to <b>build and play the preview</b> and scrub through your cut. When it
looks right, choose <b>File ▸ Export movie…</b> ({K('Ctrl')}+{K('E')}), pick a preset
(MP4 for general use, YouTube 1080p, Instagram square…) and a quality, and click OK.</p>
{f('workspace', 'That is the whole round trip — import, arrange, title, polish, export.')}"""))
    S.append(guide_shortcuts.section(IM.get("shortcuts"), K))
    S.append(("Where to go next", """
<p>That is a complete movie: import → arrange → titles and transitions → polish → export.
The <b>User Guide</b> covers every feature in depth — keyframes, chroma key, compositing,
the storyboard and more. And the other <i>just a…</i> apps work the same way.</p>"""))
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
           else '<div style="font-size:3rem;font-weight:800;color:var(--accent)">MOVIEeditor</div>')
    return (f'<section class="cover"><div class="cv-inner">{top}'
            f'<div class="cv-kind">{kind}</div><div class="cv-rule"></div>'
            f'<div class="cv-sub">just a&hellip; MOVIEeditor &mdash; a timeline video editor in the spirit of Serif MoviePlus</div>'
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
<title>just a… MOVIEeditor — Quick Start Guide</title>
<style>{CSS}{COVER_CSS}{QS_CSS}</style>
<div class="page">
{cover('Quick Start Guide')}
<header class="mast"><h1>MOVIEeditor — Quick Start</h1>
<p>Make your first movie in five steps.</p></header>
<h2 style="border:0">Contents</h2><ol class="toc">{toc}</ol>
{body}
<footer style="color:var(--mute);font-size:.85rem;margin-top:3em;border-top:1px solid var(--line);padding-top:1em">
just a… MOVIEeditor Quick Start · generated {date.today().isoformat()}.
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
    TERMS = ["timeline", "track", "clip", "media bin", "import", "trim", "split",
             "ripple", "transition", "dissolve", "wipe", "title", "credits", "animation",
             "Ken Burns", "picture-in-picture", "PiP", "chroma key", "mask", "gradient",
             "CG clip", "shape", "effect", "effect stack", "Levels", "Curves",
             "white balance", "channel mixer", "speed", "reverse", "freeze", "audio",
             "ducking", "narration", "volume", "pan", "fade", "keyframe", "blend mode",
             "opacity", "compositing", "marker", "chapter", "Storyboard", "QuickMovie",
             "preview", "export", "MP4", "save frame", "project", "undo"]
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
<title>just a… MOVIEeditor — User Guide</title>
<style>{CSS}{COVER_CSS}{MANUAL_CSS}</style>
<div class="page">
{cover('User Guide')}
<header class="mast"><h1>MOVIEeditor</h1><p>User Guide — the complete reference for editing,
compositing and exporting video.</p></header>
<nav class="contents"><h2 style="border:0;font-size:1.6rem">Contents</h2><ol class="booktoc">{''.join(toc)}</ol></nav>
{''.join(body)}
<footer style="color:var(--mute);font-size:.85rem;margin-top:3em;border-top:1px solid var(--line);padding-top:1em">
just a… MOVIEeditor User Guide · generated {date.today().isoformat()} · in the spirit of Serif MoviePlus.</footer>
</div></html>"""
    (OUT / "manual.html").write_text(doc, encoding="utf-8")
    nch = sum(len(pc) for _, _, pc in numbered)
    print("wrote manual.html:", len(doc) // 1024, "KiB,", len(numbered), "parts,", nch, "chapters")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args(_REAL_ARGS)
    if Image is None:
        sys.exit("Pillow required")
    IM = capture(full=not args.quick)
    ngrab = sum(1 for k in ("workspace", "storyboard") if IM.get(k) is not None)
    ndlg = len(IM.get("_dialogs", {}))
    print(f"captured: {ngrab} window grab(s), {ndlg} dialog(s), plus GUI-free demos")
    build_quickstart(IM)
    if not args.quick:
        build_manual(IM)
    try:
        _TMP.unlink()
    except OSError:
        pass


if __name__ == "__main__":
    main()
