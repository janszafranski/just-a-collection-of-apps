#!/usr/bin/env python3
"""Is the 'How to' section still there, and does Help ▸ Tutorials still open it?

Jan, 18 December 2026, reviewing the suite by hand (JAN-737 page 5, GRAPHIC):

    "Tutorials in help menu does nothing … maybe make it open 'how to' in left
     tabs (which is missing -- put back)."

and on the same review, page 2, against WEBcreator:

    "In Assets there is no 'how to section'."

    tools/check-howto.py            # non-zero if either app has lost it
    tools/check-howto.py --census   # print what each app carries

**This guard exists because of the shape of the defect, not because of its
size.** What Jan found was not a panel that looked wrong; it was a panel that
had *gone*, with a menu item still pointing at where it used to be and doing
nothing when clicked. Neither half shows up in a screenshot, neither half makes
anything fail, and a menu item that silently does nothing is the one fault a
reader cannot tell from "I must have misunderstood what it does". So the two
halves are checked together: the panel is present, and the menu item reaches it.

Two shapes, one guard (JAN-928)
------------------------------
WEBcreator's How to was rebuilt to PAGEdesigner's shape: a table of recipes
(`HOWTO_RECIPES`, each `{id, group, title, action, keywords, steps}`) behind a
searchable, grouped tree, where the panel can run the command a recipe
describes. DRAWartist still carries the original `HOWTO_TOPICS` list of
`(job, [steps])`. Both are read here and normalised to the same dicts, because
what this guard is for -- *is it still there, and does the menu still reach it*
-- is the same question of either shape, and a guard that only understood the
newer one would have gone quiet on the app that has not been ported yet.

What is checked, per app, on the live widget tree
-------------------------------------------------
  * The table exists, has at least six jobs, and every job has at least two
    steps. The count is a floor and not a fixture: content gets added, and a
    guard that pins it to a number is a guard somebody edits past. Six is "more
    than the handful you would write to pass this".
  * Where there is an `action`, it names a command the window really has. A
    recipe is worth more than a page of the manual only because it can be run,
    and a Do it button wired to an id nobody registered is the dead-menu-item
    fault one level in. (`test_parity.HowTo` asserts the same thing from
    inside the app; this is the sweep's copy.)
  * A job is phrased as a job. The entry titled 'Publishing' is the one this
    panel is for avoiding, so a title that is a bare gerund fails -- the house
    rule here is the same one tools/check-hints.py enforces on hover text, said
    about a heading instead of a tooltip.
  * The steps name a control the reader can go and find. Every job carries at
    least one `<b>…</b>`, which is how both panels mark a menu path or a button
    label, for the reason the prose in draw.py gives: a step that says "use the
    publish command" is a step that still has to be looked up.

    This started out as "every job names a menu path (a `▸`)" and that was wrong,
    which is worth recording rather than quietly fixing: it failed three honest
    jobs on the first run -- 'Draw a shape' (the tool rail), 'Put a picture on
    the page' (this panel's own buttons) and 'Put the site online' (Publish,
    which is a menu-BAR item and has no submenu). The jobs a beginner asks about
    are disproportionately the ones that are not behind a menu, so a menu-path
    rule would have pushed the content away from them.
  * The window really shows it. GRAPHICartist must carry a QDockWidget titled
    'How to', in the LEFT dock area, tabified with Gallery -- "in left tabs" is
    where Jan asked for it and a floating panel would answer the letter of the
    note and not the note. WEBcreator must carry the collapsible section inside
    the Assets panel, which is where his own note put it.
  * Help ▸ Tutorials is **on the Help menu**, and **triggering it actually opens
    the thing**. Not "an action with that label exists somewhere", and not "is
    connected to something": the item is read off the Help menu's own actions,
    then fired, and then the panel is asked whether it is the raised tab
    (GRAPHIC) or open (WEB). Both of those weaker readings were tried first and
    both passed a tree that was broken -- see the note at the probe.

Run as a subprocess per app, offscreen, for check-hints.py's reasons: a
QApplication cannot be torn down and rebuilt in one interpreter, and a crash in
one app's constructor must not take the sweep with it.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: app directory -> (module, what the panel is called there). Two apps, because
#: two apps are what Jan asked for; a third that grows a How to belongs here and
#: the probe below needs no change to read it.
APPS = {
    "draw": "left-tab panel",
    "movie": "left-tab panel",
    "paint": "left-tab panel",
    "webcreator": "Assets panel section",
}

#: Apps whose live window cannot be built on a GitHub Actions runner, and why.
#: Per app rather than check-all.py's NOT_PORTABLE for the whole guard, because
#: the other two apps here measure fine there and would lose their CI copy.
#: Measured on JAN-1007: with MOVIEeditor in, this guard gave no verdict after
#: check-all's 180s on ubuntu-latest (run 51614785846) against 3.4s here -- the
#: same QMediaPlayer/QVideoWidget hang check-all.py records for check-hints.py
#: and check-canvas-desk.py. The pre-push hook, which is the gate, runs on the
#: machine with the apps installed and measures it there.
NOT_ON_RUNNER = {
    "movie": "its window holds a QMediaPlayer and a QVideoWidget, which do not "
             "finish building on ubuntu-latest",
}

#: The left-tab apps, and the dock How to is tabbed beside in each. MOVIEeditor
#: joined on JAN-1007, beside its Media bin, in GRAPHICartist's shape, and
#: PAINTcanvas on JAN-1008, beside its Samples.
LEFT_TAB_PARTNER = {"draw": "d_assets", "movie": "media_dock", "paint": "d_samples"}

#: The floor on content. See the docstring: a floor, not a fixture.
MIN_JOBS = 6
MIN_STEPS = 2

#: A heading that names a subject rather than a job. These are the words the
#: panel exists to not use -- 'Publishing' instead of 'Put the site online' --
#: and they are checked as a suffix of the first word so 'Publishing a site'
#: fails too.
SUBJECT_WORDS = ("publishing", "editing", "formatting", "exporting", "importing",
                 "linking", "previewing", "drawing", "tools", "options", "settings",
                 "overview", "introduction", "basics")

PROBE = r'''
import importlib, json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
app_dir, mod_name = sys.argv[1], sys.argv[2]
sys.path.insert(0, app_dir)
from PySide6.QtWidgets import QApplication, QDockWidget, QMenu, QTabBar
from PySide6.QtCore import Qt
APP = QApplication.instance() or QApplication([])
M = importlib.import_module(mod_name)
cls = next((getattr(M, c) for c in ("Main", "MainWindow") if hasattr(M, c)), None)
if cls is None:
    print(json.dumps({"error": "no window class"})); raise SystemExit(0)
# WEBcreator's after_show opens the startup chooser -- a modal dialog with
# nothing offscreen to dismiss it -- and then goes to the network. Stubbed on the
# class and before the first instance, because __init__ arms it with
# QTimer.singleShot, which binds the method there and then. (check-hints.py says
# the same thing at greater length; it learned it first.)
if hasattr(cls, "after_show"):
    cls.after_show = lambda self: None
w = cls()
w.resize(1456, 900)
w.show()
for _ in range(40):
    APP.processEvents()

#: Both table shapes, normalised to one. `HOWTO_RECIPES` is the richer one
#: (JAN-928) and wins where an app has both; `HOWTO_TOPICS` is the original
#: `(job, [steps])` list. `action` is carried through so the fault that a
#: recipe names a command nobody wired can be reported from here too, and it is
#: resolved against the live window rather than against a list of ids.
topics = []
for entry in (getattr(M, "HOWTO_RECIPES", None) or []):
    topics.append({"id": entry.get("id", ""), "group": entry.get("group", ""),
                   "title": entry.get("title", ""), "action": entry.get("action", ""),
                   "steps": list(entry.get("steps") or [])})
if not topics:
    for entry in (getattr(M, "HOWTO_TOPICS", None) or []):
        topics.append({"id": "", "group": "", "title": entry[0], "action": "",
                       "steps": list(entry[1])})
out = {"topics": topics}

#: Every action id the table names that this window cannot run. `howto_command`
#: is the app's own lookup -- the one the Do it button uses -- so this asks the
#: button's question and not a reimplementation of it.
look = getattr(w, "howto_command", None)
out["dead_actions"] = sorted({t["action"] for t in topics if t["action"]
                              and (look is None or look(t["action"]) is None)}) \
    if any(t["action"] for t in topics) else []

#: The Help action, found by walking the HELP MENU's own actions -- by label,
#: because the two apps keep their actions in different places (`self.a` in one,
#: bare locals in the other), but through the menu, because "Tutorials in help
#: menu does nothing" is the report and an action that is off the menu is an
#: action nobody can click.
#:
#: `findChildren` was the first thing this did and it was wrong: both apps parent
#: the action to the window, so taking the item off the Help menu left it a child
#: of the window, still found, still triggerable from here, and the guard passed
#: a tree with no such menu item in it. Measured, by doing exactly that.
helps = [m for m in w.findChildren(QMenu) if m.title() in ("&Help", "Help")]
act = next((a for m in helps for a in m.actions()
            if "tutorial" in a.text().lower()), None)
out["help_menus"] = len(helps)
out["menu_item"] = act.text() if act is not None else ""
out["menu_tip"] = act.toolTip() if act is not None else ""

def left_tabbar_current():
    """The raised tab's text in the left dock area's tab bar, or ''."""
    best = ""
    for tb in w.findChildren(QTabBar):
        labels = [tb.tabText(i) for i in range(tb.count())]
        if "How to" in labels and tb.isVisible():
            best = tb.tabText(tb.currentIndex())
    return best

PARTNER = json.loads(sys.argv[3])
if mod_name in PARTNER:
    # JAN-1006: every tool, panel and menu turns How to to a job, and every
    # picture still matches the window it was taken of. Both answered by the
    # app's own methods, which the panel itself uses.
    out["unmapped"] = w.howto_unmapped() if hasattr(w, "howto_unmapped") else ["no howto_unmapped()"]
    out["stale"] = w.howto_stale() if hasattr(w, "howto_stale") else ["no howto_stale()"]
    d = next((x for x in w.findChildren(QDockWidget) if x.windowTitle() == "How to"), None)
    out["panel"] = d is not None
    out["left"] = bool(d is not None and w.dockWidgetArea(d) == Qt.LeftDockWidgetArea)
    partner = getattr(w, PARTNER[mod_name], None)
    out["partner"] = partner.windowTitle() if partner is not None else PARTNER[mod_name]
    out["tabbed"] = bool(d is not None and partner is not None
                         and d in w.tabifiedDockWidgets(partner))
    out["open_before"] = left_tabbar_current()
    if act is not None:
        act.trigger()
        for _ in range(10):
            APP.processEvents()
    out["open_after"] = left_tabbar_current()
    out["opens"] = out["open_after"] == "How to"
else:
    hdr = getattr(w, "howto_hdr", None)
    # The recipe tree, since JAN-928 rebuilt the drop-down into one. Either is
    # accepted as "the body", so this reads an app mid-port as well as a ported
    # one -- it is the heading plus a body that is the panel, not the class of
    # the body.
    pick = getattr(w, "howto_tree", None) or getattr(w, "howto_pick", None)
    out["panel"] = bool(hdr is not None and pick is not None)
    # Inside the Assets panel, not merely somewhere in the window: Jan's note put
    # it in Assets, and a section parented anywhere else would pass a findChildren.
    host = hdr
    while host is not None and host.objectName() != "assetpanel":
        host = host.parentWidget()
    out["left"] = host is not None
    out["tabbed"] = True                  # a section, not a tab; nothing to check
    out["open_before"] = "open" if (pick is not None and pick.isVisible()) else "shut"
    if act is not None:
        act.trigger()
        for _ in range(10):
            APP.processEvents()
    out["open_after"] = "open" if (pick is not None and pick.isVisible()) else "shut"
    out["opens"] = out["open_after"] == "open"

print(json.dumps(out))
'''


def probe(app):
    """Run PROBE for `app` and return its dict, or {'error': ...}."""
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        r = subprocess.run([sys.executable, "-c", PROBE, str(ROOT / "apps" / app), app,
                            json.dumps(LEFT_TAB_PARTNER)],
                           capture_output=True, text=True, timeout=300, env=env)
    except subprocess.TimeoutExpired:
        return {"error": "the window did not finish building in 300s"}
    line = (r.stdout or "").strip().splitlines()
    if not line:
        return {"error": f"the probe printed nothing (exit {r.returncode})\n"
                         + (r.stderr or "").strip()[-800:]}
    try:
        return json.loads(line[-1])
    except json.JSONDecodeError:
        return {"error": "the probe printed something that is not its result:\n"
                         + line[-1][:400]}


def faults(app, where, d):
    """Every way `app`'s How to has slipped, as sentences naming the app."""
    bad = []
    if d.get("error"):
        return [f"{app}: could not be measured -- {d['error']}"]

    topics = d.get("topics") or []
    if len(topics) < MIN_JOBS:
        bad.append(f"{app}: {len(topics)} job(s) in the How to table, which is under the "
                   f"floor of {MIN_JOBS} -- a How to panel that answers five questions "
                   f"is a list of links")
    for entry in topics:
        title, steps = entry["title"], entry["steps"]
        if len(steps) < MIN_STEPS:
            bad.append(f"{app}: the job '{title}' has {len(steps)} step(s); "
                       f"{MIN_STEPS} is the floor")
        first = title.split()[0].lower().strip(':,') if title.split() else ''
        if first in SUBJECT_WORDS:
            bad.append(f"{app}: '{title}' names a subject, not a job -- say what the "
                       f"reader is trying to do ('Put the site online', not "
                       f"'Publishing')")
        if not any('<b>' in s for s in steps):
            bad.append(f"{app}: no step under '{title}' names a control the reader can "
                       f"go and find (no '<b>' round a menu path or a button label), "
                       f"so a reader who follows it still has to go looking")

    for gap in d.get("unmapped") or []:
        bad.append(f"{app}: {gap} -- clicking it leaves How to where it was, and Jan "
                   f"asked for every tool, panel and menu to turn it (JAN-1003 e)")
    for pic in d.get("stale") or []:
        bad.append(f"{app}: How to picture {pic}")

    for action in d.get("dead_actions") or []:
        bad.append(f"{app}: a recipe's Do it names '{action}', which is not a command "
                   f"this window has -- a button that cannot do what the steps say is "
                   f"the dead menu item again, one level in")

    if not d.get("panel"):
        bad.append(f"{app}: there is no How to {where} in the window at all -- this is "
                   f"the state Jan reported on 18 December 2026")
    elif not d.get("left"):
        bad.append(f"{app}: the How to panel exists but is not in the {where} Jan asked "
                   f"for it in")
    elif not d.get("tabbed"):
        bad.append(f"{app}: the How to panel is not tabbed beside "
                   f"{d.get('partner') or 'Gallery'}, so it is not in the left tabs")

    if not d.get("help_menus"):
        bad.append(f"{app}: no Help menu was found to look in, so this guard cannot "
                   f"answer its own question -- the menu was renamed, or it is built "
                   f"somewhere this probe does not reach")
    elif not d.get("menu_item"):
        bad.append(f"{app}: the Help menu has no Tutorials item on it")
    elif not d.get("opens"):
        bad.append(f"{app}: Help ▸ {d['menu_item']} does not open the How to {where} "
                   f"(it went from '{d.get('open_before')}' to '{d.get('open_after')}') "
                   f"-- an item that does nothing is the fault, not a missing connection")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--census", action="store_true",
                    help="print what each app carries and exit 0 unless it is broken")
    args = ap.parse_args()

    bad, seen, skipped = [], {}, []
    on_runner = os.environ.get("GITHUB_ACTIONS") == "true"
    for app, where in APPS.items():
        if on_runner and app in NOT_ON_RUNNER:
            skipped.append(app)
            print(f"{app}: not measured on this runner -- {NOT_ON_RUNNER[app]}")
            continue
        d = probe(app)
        seen[app] = d
        bad += faults(app, where, d)

    if args.census:
        for app, d in seen.items():
            if d.get("error"):
                print(f"{app}: {d['error']}"); continue
            print(f"{app}: {len(d['topics'])} job(s), panel={d['panel']} "
                  f"placed={d['left']} tabbed={d['tabbed']} "
                  f"menu={d['menu_item'] or '(none)'} opens={d['opens']}")
            group = None
            for t in d["topics"]:
                if t["group"] and t["group"] != group:
                    group = t["group"]
                    print(f"  -- {group}")
                runs = f"  -> {t['action']}" if t["action"] else ""
                print(f"    {t['title']}  ({len(t['steps'])} steps){runs}")

    if bad:
        print(f"\n{len(bad)} fault(s):")
        for b in bad:
            print(f"  {b}")
        print("\nJan asked for a How to panel in GRAPHICartist's left tabs and a How to\n"
              "section in WEBcreator's Assets, both reachable from Help ▸ Tutorials\n"
              "(JAN-753). A menu item that silently does nothing is the fault that\n"
              "opened the card.")
        return 1
    jobs = sum(len(d.get("topics") or []) for d in seen.values())
    note = f" ({', '.join(skipped)} not measured on this runner)" if skipped else ""
    print(f"how-to: OK -- {len(seen)} app(s), {jobs} job(s) between them, each panel "
          f"where Jan asked for it and Help ▸ Tutorials opens it{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
