#!/usr/bin/env bash
# install.sh — just a... CREATORsuite: a tiny launcher for the "just a..."
# app family. Lists the installed apps, launches them, and shows an Update button
# when a newer version is published. Run as your normal user; nothing needs root.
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

# BIN / DATA / APPS / APPDIR come from the SESSION, not from this shell — see
# tools/install-common.sh for the /tmp sandbox this replaces (JAN-157).
for candidate in "$SELF/../../tools/install-common.sh" "$SELF/install-common.sh"; do
  # shellcheck source=../../tools/install-common.sh
  if [[ -r "$candidate" ]]; then . "$candidate"; break; fi
done
command -v jaca_init >/dev/null 2>&1 || die "tools/install-common.sh not found."
jaca_init "$SELF" collectionofapps "just a... CREATORsuite" "$@"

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
  if ! "$VENV/bin/python" -m pip install PySide6; then
    rm -rf "$VENV"
    die "Could not download with pip. Check your internet and try again, or install from your
distro and re-run:  apt install python3-pyside6.qtwidgets  /  dnf install python3-pyside6  /  pacman -S pyside6"
  fi
  "$VENV/bin/python" -c 'import PySide6' 2>/dev/null || die "PySide6 still won't import after install."
  PYRUN="$VENV/bin/python"
  log "Private environment ready."
fi

log "Installing the launcher app"
install -Dm755 "$SELF/collectionofapps.py" "$DATA/collectionofapps/collectionofapps.py"
install -Dm644 "$SELF/banner.png" "$DATA/collectionofapps/banner.png"
install -Dm644 "$SELF/bmc-qr.png" "$DATA/collectionofapps/bmc-qr.png"   # the Buy-Me-a-Coffee QR (JAN-911)
# The guides: the User Guide, and the Quick Start in both forms (JAN-766). The
# app opens the PDF when it is there and the HTML when it is not, so both are
# installed. `continue` rather than `&&` as the body's last command, because
# under `set -e` a missing file on the final pass would end the install here.
for d in manual.html quickstart.pdf quickstart.html; do
  [[ -f "$SELF/$d" ]] || continue
  install -Dm644 "$SELF/$d" "$DATA/collectionofapps/$d"
done

# Jan's own licensed typefaces, installed into the session's font directory so
# every program sees them (assets/README.md). Shared by the whole suite, so any
# one app's installer puts them in place and the rest find them already there.
jaca_install_licensed_fonts

log "Installing the icon"
for sz in 32 48 64 128 256; do
  [[ -f "$SELF/icon-$sz.png" ]] && install -Dm644 "$SELF/icon-$sz.png" "$DATA/icons/hicolor/${sz}x${sz}/apps/collectionofapps.png"
done
[[ -f "$SELF/icon-256.png" ]] && install -Dm644 "$SELF/icon-256.png" "$DATA/collectionofapps/icon.png"
# Not for a reference build: these write a cache into the tree they are given,
# and --check would then compare that cache against your real one.
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f "$DATA/icons/hicolor" 2>/dev/null || true
fi

log "Installing the command"
install -d "$BIN"
cat > "$BIN/collectionofapps" <<LAUNCH
#!/usr/bin/env bash
exec "$PYRUN" "$APPDIR/collectionofapps.py" "\$@"
LAUNCH
chmod 755 "$BIN/collectionofapps"

log "Installing the menu entry"
jaca_install_desktop_entry

if [[ -z "$JACA_REFERENCE" ]]; then
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true

  log "Done. Open \"just a... CREATORsuite\" from your app menu, or run: collectionofapps"
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not on your PATH, so the menu entry works but the command will not." ;;
  esac
  log "To confirm it landed where your session looks:  bash $SELF/install.sh --check"
fi
