#!/usr/bin/env python3
"""Photograph the readout mid-drag, on the real session: the size of a box being
sized, and (JAN-409) the position of one being moved.

JAN-355 asks for the readout to be shown working rather than described, and
`shoot-flat.py` says why that is not the same as a `QWidget.grab()`:

    There is no display in an agent run, so these are `QWidget.grab()` renders
    on Qt's offscreen platform -- exact in shape and colour, but not a
    photograph of his session.

This one is a photograph. The app is started on Jan's live Hyprland through the
real Wayland socket, with his own colour scheme, and `grim` captures the window
off the compositor -- so what comes out has been through the whole stack:
Hyprland, the Wayland buffer, his fonts, his palette, his display scale.

    tools/shoot-readout.py                  # all three apps, both readouts
    tools/shoot-readout.py --only draw      # one app
    tools/shoot-readout.py --mode move      # just the position readout
    tools/shoot-readout.py --out DIR        # where the PNGs go

The one thing it does synthesise is the hand. A readout only exists while a
button is held, and a screenshot taken after the drag ends is a screenshot of
nothing -- so the drag is driven by posting real `QMouseEvent`s to the canvas
and then *not* releasing, which leaves the application sitting in exactly the
state a held mouse button leaves it in. Qt cannot tell the difference; the
alternative was to take the pointer away from Jan with `ydotool` while he is
using his desktop.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: One drag per app, chosen to be the gesture Jan would most obviously try:
#: drag out a new box on an empty document. `tool` is what to select first,
#: `canvas` is the attribute on the main window the events are posted to, and
#: `press`/`to` are *fractions* of the canvas rather than pixels -- Hyprland
#: tiles the window into whatever slot the workspace has going, so a drag
#: written in pixels lands off the edge of a narrow one. `zoom` is run before
#: the drag where the app would otherwise open at a zoom that makes the
#: readout technically right and useless to look at.
#:
#: `move` is JAN-409's shot of the same widget: the box from `press`/`to` is
#: dragged out and *released* first, because a move needs something already
#: there to move, and then grabbed by its middle and taken to `move["to"]` with
#: the button still down. `move["tool"]` is what to pick up for the move itself,
#: or None to stay on the tool that drew the box.
SHOTS = {
    "draw": dict(
        title="GRAPHICartist", cls="Main", canvas="canvas", viewport=False,
        tool="rect", press=(0.10, 0.08), to=(0.55, 0.38), zoom=None,
        move=dict(tool="select", to=(0.60, 0.50)),
    ),
    "paint": dict(
        title="PAINTcanvas", cls="Main", canvas="canvas", viewport=False,
        tool="mrect", press=(0.08, 0.07), to=(0.45, 0.30), zoom=None,
        # A marquee cannot be moved in PAINTcanvas, and nothing else on its
        # canvas can either -- the one positioning gesture it has is the crop
        # frame dragged by its inside, so that is what this photographs.
        move=dict(tool="crop", setup_tool="crop", to=(0.55, 0.45)),
    ),
    "pagecreator": dict(
        title="PAGEdesigner", cls="MainWindow", canvas="view", viewport=True,
        tool="rect", press=(0.15, 0.12), to=(0.70, 0.52), zoom=1.0,
        # Releasing the frame tool creates the frame, selects it and hands the
        # Pointer back, which is the state a person moves something from.
        move=dict(tool="pointer", to=(0.50, 0.50)),
    ),
}

MODES = ("sizing", "move")

PROBE = r'''
import importlib.util, json, os, sys, time
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog

path, shot, marker, mode = json.loads(sys.argv[1])
app = QApplication([marker])
app.setApplicationName(marker)

spec = importlib.util.spec_from_file_location("appmod", path)
mod = importlib.util.module_from_spec(spec); sys.modules["appmod"] = mod
spec.loader.exec_module(mod)

# The same two calls the app's own main() makes, so the window comes up in Jan's
# scheme and not in Fusion grey.
if hasattr(mod, "theme_follow_desktop"):
    mod.theme_follow_desktop(app)
if hasattr(mod, "ThemeKeeper"):
    try:
        app._keeper = mod.ThemeKeeper(app)
    except Exception:
        pass

win = getattr(mod, shot["cls"])()
win.resize(1200, 820)
win.setWindowTitle(marker)
win.show()


def clear_dialogs():
    """PAGEdesigner opens on its Quick Start dialog, which is what a person
    closes before they draw anything. It does not come up with the window --
    it arrives a moment later, so this runs on a repeat until the drag."""
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QDialog) and w.isVisible():
            w.close()
    QApplication.processEvents()


def drag():
    """Press on the canvas and move, without releasing -- the state a held
    button leaves the application in, which is the only state either readout
    exists in. In `move` mode a box is dragged out and released first, because
    a move needs something already on the canvas to move."""
    clear_dialogs()
    mv = shot.get("move") or {}
    setup_tool = mv.get("setup_tool", shot["tool"]) if mode == "move" else shot["tool"]
    if hasattr(win, "set_tool"):
        win.set_tool(setup_tool)
    holder = getattr(win, shot["canvas"])
    if shot["zoom"] and hasattr(holder, "set_zoom"):
        holder.set_zoom(shot["zoom"])
    target = holder.viewport() if shot["viewport"] else holder
    target.setFocus()
    # The drag is a fraction of what is on screen, not of the canvas widget:
    # these canvases are the size of the whole document inside a scroll area,
    # so a fraction of the widget would mostly be somewhere you cannot see.
    seen = target.parentWidget() or target
    w, h = seen.width(), seen.height()
    a = QPointF(shot["press"][0] * w, shot["press"][1] * h)
    b = QPointF(shot["to"][0] * w, shot["to"][1] * h)
    g = target.mapToGlobal(QPoint(0, 0))

    def send(kind, pos, buttons):
        ev = QMouseEvent(kind, pos, QPointF(g.x() + pos.x(), g.y() + pos.y()),
                         Qt.LeftButton, buttons, Qt.NoModifier)
        QApplication.sendEvent(target, ev)

    def sweep_to(a, b, buttons=Qt.LeftButton, steps=5):
        # A few steps rather than one jump: some canvases only start the drag on
        # the second move, and a real hand never teleports either.
        for i in range(1, steps + 1):
            t = i / float(steps)
            send(QEvent.MouseMove, QPointF(a.x() + (b.x() - a.x()) * t,
                                           a.y() + (b.y() - a.y()) * t), buttons)

    send(QEvent.MouseButtonPress, a, Qt.LeftButton)
    sweep_to(a, b)
    if mode == "move":
        send(QEvent.MouseButtonRelease, b, Qt.NoButton)
        QApplication.processEvents()
        if mv.get("tool") and hasattr(win, "set_tool"):
            win.set_tool(mv["tool"])
        grab = QPointF((a.x() + b.x()) / 2.0, (a.y() + b.y()) / 2.0)
        to = QPointF(mv["to"][0] * w, mv["to"][1] * h)
        send(QEvent.MouseButtonPress, grab, Qt.LeftButton)
        sweep_to(grab, to)
    target.update()
    print("DRAGGED", flush=True)


sweep = QTimer()
sweep.setInterval(400)
sweep.timeout.connect(clear_dialogs)
sweep.start()
QTimer.singleShot(6000, sweep.stop)
QTimer.singleShot(6100, drag)
sys.exit(app.exec())
'''


def hypr_env() -> dict:
    """Jan's live session: the Wayland socket and the Hyprland instance whose
    control socket actually answers. There is more than one signature left in
    the runtime directory -- the dead ones are previous logins."""
    env = dict(os.environ)
    env["XDG_RUNTIME_DIR"] = "/run/user/1000"
    env["WAYLAND_DISPLAY"] = "wayland-1"
    env.pop("QT_QPA_PLATFORM", None)
    env["QT_QPA_PLATFORM"] = "wayland;xcb"
    base = Path("/run/user/1000/hypr")
    live = None
    for sig in sorted(base.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        probe = subprocess.run(["hyprctl", "-i", sig.name, "version"],
                               capture_output=True, env={**env,
                                                         "HYPRLAND_INSTANCE_SIGNATURE": sig.name})
        if probe.returncode == 0:
            live = sig.name
            break
    if live is None:
        raise SystemExit("no live Hyprland instance answered on /run/user/1000/hypr")
    env["HYPRLAND_INSTANCE_SIGNATURE"] = live
    return env


def window_geometry(env: dict, pid: int) -> str | None:
    """The `grim -g` geometry of the window this run put up, found by its
    process id. Not by title and not by class: Jan has his own PAGEdesigner and
    PAINTcanvas open while this runs, grabbing one of his would be both wrong
    and rude, and the titles are no help because each app renames its own window
    to the document a moment after it maps."""
    out = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True,
                         text=True, env=env)
    for c in json.loads(out.stdout or "[]"):
        if c.get("pid") == pid:
            x, y = c["at"]
            w, h = c["size"]
            return f"{x},{y} {w}x{h}"
    return None


def shoot(app: str, mode: str, out_dir: Path, env: dict) -> int:
    shot = SHOTS[app]
    marker = f"jan355-{app}" if mode == "sizing" else f"jan409-{app}"
    path = str(ROOT / "apps" / app / f"{app}.py")
    proc = subprocess.Popen([sys.executable, "-c", PROBE,
                             json.dumps([path, shot, marker, mode])],
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True)
    try:
        geom = None
        for _ in range(60):                      # up to 30s for the window to map
            time.sleep(0.5)
            if proc.poll() is not None:
                print(f"{app}: the app exited before it drew "
                      f"({(proc.stderr.read() or '').strip()[-400:]})", file=sys.stderr)
                return 1
            geom = window_geometry(env, proc.pid)
            if geom:
                break
        if not geom:
            print(f"{app}: no window of pid {proc.pid} appeared on the session",
                  file=sys.stderr)
            return 1
        # The window takes whatever slot Hyprland tiles it into -- this build's
        # `hyprctl dispatch` is the Lua one and does not take the old
        # `setfloating title:...` form, and resizing Jan's layout out from under
        # him to get a prettier screenshot is not worth a dispatcher hunt. The
        # drag is sized as a fraction of the canvas instead, so the shot is right
        # whatever width the window got.
        time.sleep(9.0)                          # let the queued drag land and repaint
        geom = window_geometry(env, proc.pid) or geom
        out = out_dir / f"{app}-{mode}-readout.png"
        grab = subprocess.run(["grim", "-g", geom, str(out)],
                              capture_output=True, text=True, env=env)
        if grab.returncode != 0:
            print(f"{app}: grim failed -- {grab.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"{app}: {out}  ({geom})")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", choices=sorted(SHOTS), help="shoot one app")
    ap.add_argument("--mode", choices=MODES, help="shoot one of the two readouts")
    ap.add_argument("--out", default="/tmp/jan355", help="where the PNGs go")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    env = hypr_env()
    bad = 0
    for app in ([args.only] if args.only else list(SHOTS)):
        for mode in ([args.mode] if args.mode else list(MODES)):
            bad += shoot(app, mode, out_dir, env)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
