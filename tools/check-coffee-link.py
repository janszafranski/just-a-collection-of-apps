#!/usr/bin/env python3
"""Check every app's Buy Me a Coffee item points at Jan's page.

On 2026-12-03 Jan found the wrong address in a Help menu. The handle is
`IryQXWM5Id`; the apps had been written with `janszafranski`, which is not a
Buy Me a Coffee account at all -- that URL answers 404, so the only donation
item in the suite was a button to a Not-found page.

It was wrong in more than one app, and nothing could see it:

  * the address is a bare string literal repeated once per app, eight copies
    across seven Python apps and the Qt GRAPHICartist, so fixing one says
    nothing about the others;
  * GRAPHICartist's own test compared the action's URL, status tip and hint bar
    against each other and against `Help::kCoffeeUrl` -- a closed loop that
    agreed with itself while every member of it pointed somewhere wrong;
  * two apps had been corrected in the working tree hours earlier and never
    committed or installed, so the checkout and the running app disagreed.

Hence a check outside the apps. HANDLE below is the one source of truth; every
`buymeacoffee.com/...` in every app is compared against it, and every app is
required to *have* a coffee item, because the UI spec puts it in all of them.

    python3 tools/check-coffee-link.py            # check the checkout
    python3 tools/check-coffee-link.py --installed  # check what Jan runs too

`--installed` is the second half of the fault: a correct checkout proves
nothing about ~/.local/share, which is what the menu entries actually launch.

Two things deliberately not checked here:

  * the QR in the launcher. It is a PNG, so the handle inside it is invisible
    to a diff -- but it decodes to `buymeacoffee.com/iryqxwm5id`, lowercase,
    and that is correct: buymeacoffee.com 301s the mixed-case handle to the
    lowercase one. Decoding needs zbarimg, which is not a dependency of this
    repo, so `--qr` asks for it only when it is installed.
  * whether the click works. On Wayland `QDesktopServices.openUrl` silently
    does nothing, which is a dead button with a correct address in it; that is
    JAN-196 and `open_external()`, not this.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The one source of truth. Changing Jan's page means changing this line and
# running --write nowhere: there is no --write. The apps are edited by hand and
# this check tells you which ones you missed.
HANDLE = "IryQXWM5Id"
URL = f"https://buymeacoffee.com/{HANDLE}"

# Every app that ships a Help menu. drawcreator is a command-line DrawPlus
# converter that opens Inkscape and has no menu of its own, so it is not here.
APPS = [
    "collectionofapps",
    "digitalartist",
    "draw",
    "movie",
    "pagecreator",
    "paint",
    "webcreator",
]

# A complete handle only. `'https://buymeacoffee.com/' + url.strip()` in
# webcreator and pagecreator -- the dialog that lets Jan paste a different
# page -- has no handle after the slash and is not a hit.
LINK = re.compile(r"buymeacoffee\.com/([A-Za-z0-9_-]+)")

# The menu label. All seven spell it the same way; three route it through
# self.act(), three through addAction(), one through self._act().
ITEM = re.compile(r"Buy Me a Coffee", re.IGNORECASE)

QR = ROOT / "apps" / "collectionofapps" / "bmc-qr.png"


def installed_root() -> Path:
    """Where the menu entries launch from -- the SESSION's data home.

    Emphatically not this shell's. An agent run exports XDG_DATA_HOME *and
    HOME* into a /tmp sandbox, so a check that trusted its own environment
    reports every app missing and is believed, which is JAN-78 wearing a
    different hat. tools/xdg-session-paths.sh already answers this for the
    installers; ask it rather than keeping a second opinion here.
    """
    helper = ROOT / "tools" / "xdg-session-paths.sh"
    try:
        out = subprocess.run(
            ["bash", "-c", f'source "{helper}"; xdg_session_paths_resolve; '
                            'printf %s "$XDGS_DATA_HOME"'],
            capture_output=True, text=True, timeout=30, check=True).stdout.strip()
        if out:
            return Path(out)
    except (OSError, subprocess.SubprocessError):
        pass
    # Last resort: the passwd home, never $HOME, for the reason above.
    import pwd
    return Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local" / "share"


def check_source(label: str, text: str) -> list[str]:
    faults = []
    handles = set(LINK.findall(text))
    if not handles:
        faults.append(f"{label}: no buymeacoffee.com address at all")
    for found in sorted(handles):
        if found != HANDLE:
            faults.append(f"{label}: points at buymeacoffee.com/{found}, not /{HANDLE}")
    if not ITEM.search(text):
        faults.append(f"{label}: no 'Buy Me a Coffee' item in the Help menu")
    return faults


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--installed", action="store_true",
                    help="also check the copies under the session's data home")
    ap.add_argument("--qr", action="store_true",
                    help="also decode apps/collectionofapps/bmc-qr.png (needs zbarimg)")
    args = ap.parse_args()

    faults: list[str] = []
    checked = 0

    for app in APPS:
        src = ROOT / "apps" / app / f"{app}.py"
        if not src.is_file():
            faults.append(f"{app}: {src.relative_to(ROOT)} is missing")
            continue
        faults += check_source(app, src.read_text(encoding="utf-8", errors="ignore"))
        checked += 1

        if args.installed:
            ins = installed_root() / app / f"{app}.py"
            if not ins.is_file():
                faults.append(f"{app}: not installed at {ins}")
                continue
            faults += check_source(f"{app} (installed)",
                                   ins.read_text(encoding="utf-8", errors="ignore"))

    if args.qr:
        zbarimg = shutil.which("zbarimg")
        if not zbarimg:
            print("note: zbarimg is not installed, so the QR was not decoded")
        elif not QR.is_file():
            faults.append(f"QR: {QR.relative_to(ROOT)} is missing")
        else:
            out = subprocess.run([zbarimg, "--quiet", "--raw", str(QR)],
                                 capture_output=True, text=True).stdout.strip()
            # buymeacoffee.com 301s IryQXWM5Id -> iryqxwm5id, so the QR is
            # allowed to carry either case. Anything else is a wrong page.
            if out.rstrip("/").lower() != URL.lower():
                faults.append(f"QR: decodes to {out!r}, not {URL}")

    if faults:
        print(f"{len(faults)} fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1

    where = "checkout and installed copies" if args.installed else "checkout"
    print(f"{checked} apps, {where}: all point at {URL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
