#!/usr/bin/env bash
# install.sh — just a... WEBcreator: design a website by laying pages out, then
# publish it as plain HTML. One Python file plus a launcher, a menu entry and
# the .webc file type. Run as your normal user; nothing here needs root.
#
#   install.sh            install or upgrade
#   install.sh --where    print the destinations and where each came from
#   install.sh --check    report whether the install matches this checkout, and
#                         whether it is where your session will find it
set -euo pipefail
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log()  { printf '\033[1;36m::\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }
[[ ${EUID:-$(id -u)} -eq 0 ]] && die "Run as your normal user, not root."

# BIN / DATA / APPS / MIME / APPDIR come from the SESSION, not from this shell
# — see tools/install-common.sh for the /tmp sandbox this replaces (JAN-157).
for candidate in "$SELF/../../tools/install-common.sh" "$SELF/install-common.sh"; do
  # shellcheck source=../../tools/install-common.sh
  if [[ -r "$candidate" ]]; then . "$candidate"; break; fi
done
command -v jaca_init >/dev/null 2>&1 || die "tools/install-common.sh not found."
JACA_MIME=1   # this one registers a file type, so --where lists it
jaca_init "$SELF" webcreator "just a... WEBcreator" "$@"

command -v python3 >/dev/null 2>&1 || die "python3 not found."
PYRUN="python3"
VENV="$APPDIR/venv"

# --- Debian/Mint/Ubuntu: make sure the system pieces Qt and venv need are present.
# A fresh Mint/Ubuntu lacks libxcb-cursor0 (so a PySide6/Qt app starts but shows
# NO window -- the "nothing happens" symptom) and, when PySide6 isn't already
# installed, python3-venv/pip (so the private environment can't be built).
# Install them with apt up front. On non-apt distros (Arch, Fedora, ...) this is
# a no-op, so it is safe everywhere.
ensure_system_deps() {
  # Not during a --check reference build: that only wants the files this
  # script copies, and asking for a sudo password to answer a question about
  # which files are installed would be absurd.
  if [[ -n "$JACA_REFERENCE" ]]; then return 0; fi
  command -v apt-get >/dev/null 2>&1 || return 0
  local need=()
  dpkg -s libxcb-cursor0 >/dev/null 2>&1 || need+=(libxcb-cursor0)
  if ! python3 -c 'import PySide6' >/dev/null 2>&1; then
    dpkg -s python3-venv >/dev/null 2>&1 || need+=(python3-venv)
    dpkg -s python3-pip  >/dev/null 2>&1 || need+=(python3-pip)
  fi
  [ ${#need[@]} -eq 0 ] && return 0
  warn "Installing the system packages this needs (you'll be asked for your password): ${need[*]}"
  if ! { sudo apt-get update -y && sudo apt-get install -y "${need[@]}"; }; then
    warn "Could not install them automatically. If the app won't start, run:  sudo apt install ${need[*]}"
  fi
}
ensure_system_deps
if [[ -n "$JACA_REFERENCE" ]]; then
  # A reference build exists to be compared against, not to be run: it must
  # not download 150 MB of PySide6 into a throwaway tree, and must not touch
  # the private environment the real install set up.
  PYRUN="python3"
elif python3 -c 'import PySide6' 2>/dev/null; then
  log "Found PySide6 — using your system Python."
elif [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c 'import PySide6' 2>/dev/null; then
  log "Using the private environment already set up for this app."
  PYRUN="$VENV/bin/python"
else
  log "PySide6 isn't installed on this system — setting up a private environment for the app."
  log "(a one-off download of ~150 MB; needs an internet connection)"
  if ! python3 -m venv --help >/dev/null 2>&1; then
    die "Python's 'venv' module is missing. Install it, then re-run this installer:
     Mint / Ubuntu / Debian:  sudo apt install python3-venv python3-pip
     Fedora:                  sudo dnf install python3-pip"
  fi
  rm -rf "$VENV"
  python3 -m venv "$VENV" || die "Could not create a Python environment at $VENV"
  "$VENV/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
  log "Downloading PySide6 (this can take a minute)…"
  if ! "$VENV/bin/python" -m pip install PySide6 beautifulsoup4; then
    rm -rf "$VENV"
    die "Could not download with pip. Check your internet and try again, or install from your
distro and re-run:  apt install python3-pyside6.qtwidgets  /  dnf install python3-pyside6  /  pacman -S pyside6"
  fi
  "$VENV/bin/python" -c 'import PySide6' 2>/dev/null || die "PySide6 still won't import after install."
  PYRUN="$VENV/bin/python"
  log "Private environment ready."
fi

log "Installing the app"
install -Dm755 "$SELF/webcreator.py" "$DATA/webcreator/webcreator.py"
# Bundled fonts (shared across the just a... suite): a copy beside the app so it loads
# them even where they aren't installed, plus desktop-wide registration via fontconfig.
if compgen -G "$SELF/fonts/*.ttf" >/dev/null 2>&1; then
  echo ":: Installing the bundled fonts"
  install -d "$APPDIR/fonts"; cp "$SELF/fonts/"*.ttf "$APPDIR/fonts/" 2>/dev/null || true
  [ -f "$SELF/fonts/README.txt" ] && cp "$SELF/fonts/README.txt" "$APPDIR/fonts/" 2>/dev/null || true
  FONTDIR="$DATA/fonts/just-a-suite"; install -d "$FONTDIR"; cp "$SELF/fonts/"*.ttf "$FONTDIR/" 2>/dev/null || true
  if [[ -z "$JACA_REFERENCE" ]]; then
    command -v fc-cache >/dev/null && fc-cache -f "$FONTDIR" >/dev/null 2>&1 || true
  fi
fi
install -Dm644 "$SELF/test_webplus_import.py" "$DATA/webcreator/test_webplus_import.py"
# The 89 template page trees and their colour schemes. The app runs without
# it — the Startup Assistant just falls back to the three design templates —
# so this is installed beside the app, not demanded by it.
install -Dm644 "$SELF/serif-templates.json" "$DATA/webcreator/serif-templates.json"
install -Dm644 "$SELF/banner.png" "$DATA/webcreator/banner.png"
# The How to pictures (JAN-1009), read from beside the program. Replaced whole, so
# a picture a later version no longer takes is not left behind.
rm -rf "$DATA/webcreator/howto"
install -d "$DATA/webcreator/howto"
install -m644 "$SELF/howto/"*.png "$DATA/webcreator/howto/"
# The two guides, each in both forms. Generated by tools/build-webmanual.py and
# committed on main (JAN-715); the app prefers the PDF and falls back to the
# HTML, so a missing one is a Help menu entry that does nothing rather than an
# install that fails -- which is why these are conditional and quickstart.html
# is no longer also installed unconditionally a line above this.
for d in manual.pdf quickstart.pdf manual.html quickstart.html; do
  [[ -f "$SELF/$d" ]] && install -Dm644 "$SELF/$d" "$DATA/webcreator/$d"
done
install -Dm644 "$SELF/guide_example_site.png" "$DATA/webcreator/guide_example_site.png"
# The reader that opens a real .wpp. Until now this meant "a serif-linux
# checkout on this machine", so Open ▸ WebPlus Site was a menu item that only
# worked on the machine the reader was written on. It travels with the app now;
# a checkout still wins where there is one (WPP_READER_BUNDLED in webcreator.py).
jaca_install_asset_tree serif-reader
# And what WebPlus installed with *itself*. A Serif theme background, social
# icon or placeholder was linked rather than embedded: the publication holds an
# absolute C:\Program Files path and no pixels at all, so without these the home
# page of Jan's 2015 site opens white with his text floating on it. 14 files,
# 292 KB, off his own install media — see assets/theme-assets/README.md.
jaca_install_asset_tree theme-assets

# Jan's own licensed typefaces, installed into the session's font directory so
# every program sees them (assets/README.md). Shared by the whole suite, so any
# one app's installer puts them in place and the rest find them already there.
jaca_install_licensed_fonts

log "Installing the icon"
for sz in 32 48 64 128 256; do
  [[ -f "$SELF/icon-$sz.png" ]] && install -Dm644 "$SELF/icon-$sz.png" "$DATA/icons/hicolor/${sz}x${sz}/apps/webcreator.png"
done
# Not for a reference build: these write a cache into the tree they are given,
# and --check would then compare that cache against your real one.
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f "$DATA/icons/hicolor" 2>/dev/null || true
fi

log "Installing the launcher"
install -d "$BIN"
cat > "$BIN/webcreator" <<LAUNCH
#!/usr/bin/env bash
exec "$PYRUN" "$APPDIR/webcreator.py" "\$@"
LAUNCH
chmod 755 "$BIN/webcreator"

# `webcreator.desktop` claims `application/x-serif-webplus` as well as its own
# type, so a .wpp offers WEBcreator under "Open With" (JAN-263). The naming
# rule behind that choice is written out once, in apps/pagecreator/install.sh.
#
# The type is declared by serif-linux, not here — see the same comment there.
WPP_TYPE=application/x-serif-webplus

# What opens a .wpp right now, asked BEFORE the entry starts claiming the
# type. This is the one place this installer differs from PAGEdesigner and
# .ppp, and the difference is deliberate: Jan has 12 existing WebPlus sites,
# 717 pages, and `just a WEBwriter` is what opens them today; WEBcreator
# imports a .wpp into a new .webc document instead, which is a different job
# on the same file. Which of the two a double-click should reach is his call.
#
# Claiming the type is not a neutral act, though — with no preference recorded
# the desktop takes the first handler in cache order, and `webcreator.desktop`
# sorts ahead of `webwriter.desktop`. So the answer is recorded here and
# written back below, which also satisfies what JAN-263 asked for: a type with
# two handlers gets a stated preference instead of an accident of ordering.
#
#   xdg-mime default webcreator.desktop application/x-serif-webplus
#
# is the one command that switches it over, and this will not undo it: on the
# next run that is what the query returns and it is written straight back.
WPP_WAS=""
[[ -n "$JACA_REFERENCE" ]] || WPP_WAS="$(jaca_mime_default "$WPP_TYPE")"

log "Installing the menu entry and the .webc and .wpp file types"
jaca_install_desktop_entry
install -Dm644 "$SELF/webcreator-mime.xml" "$MIME/packages/webcreator.xml"

# A reference build registers nothing with the desktop: these write caches
# into the tree they are given, and xdg-mime would change your real default
# application to answer a question about which files are installed.
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v update-mime-database    >/dev/null && update-mime-database "$MIME" 2>/dev/null || true
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
  jaca_xdg_mime_default webcreator.desktop application/x-webcreator-site

  if [[ -n "$WPP_WAS" ]]; then
    jaca_xdg_mime_default "$WPP_WAS" "$WPP_TYPE"
    if [[ "$WPP_WAS" != webcreator.desktop ]]; then
      log "A .wpp still opens in ${WPP_WAS%.desktop}; WEBcreator is under \"Open With\""
    fi
  fi

  if [[ -f "$MIME/globs2" ]] && ! grep -q ":$WPP_TYPE:" "$MIME/globs2"; then
    warn "Nothing on this machine registers $WPP_TYPE, so .wpp has no type to"
    warn "  associate. Install serif-linux (it declares it) or a .wpp will not offer"
    warn "  WEBcreator. File ▸ Open ▸ WebPlus Site still works."
  fi
fi

# Opening Serif WebPlus .wpp sites is the one thing that needs something else on
# the machine: the Serif-for-Linux checkout, whose serif.webplus does the
# reading. Everything else works without it, so this is a note, not a failure.
#
# HOME is handed in rather than inherited: expanduser('~') reads it, and under
# an agent run it is a /tmp sandbox, so this looked for the checkout in a
# directory that has never held anything and reported it missing.
if [[ -z "$JACA_REFERENCE" ]]; then
  if ! HOME="$XDGS_HOME" python3 - <<'PY' 2>/dev/null
import os, sys
for p in ('~/src/serif-linux', '~/Documents/Development/serif-linux', '~/serif-linux', '~/.local/opt/serif-linux'):
    if os.path.isfile(os.path.join(os.path.expanduser(p), 'serif', 'webplus.py')):
        sys.exit(0)
sys.exit(1)
PY
  then
    warn "No Serif-for-Linux checkout found, so File ▸ Open WebPlus Site… will ask where it is.
     Everything else — new sites, templates, importing a website folder, publishing — works without it."
  fi

  log "Done. Open \"just a... WEBcreator\" from your app menu, or run: webcreator"
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not on your PATH, so the menu entry works but the command will not." ;;
  esac
  log "To confirm it landed where your session looks:  bash $SELF/install.sh --check"
fi
