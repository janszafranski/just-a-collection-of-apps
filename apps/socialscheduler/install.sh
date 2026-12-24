#!/usr/bin/env bash
# install.sh — just a... SOCIALscheduler: plan, queue and send social media posts. Run as your normal user.
#   install.sh            install or upgrade
#   install.sh --where    print the destinations and where each came from
#   install.sh --check    report whether the install matches this checkout, and
#                         whether it is where your session will find it
#
# Also installs the background timer: a systemd USER timer that runs the due
# posts every minute (socialscheduler-due.{service,timer} in the directory
# `systemd --user` reads units from — ~/.config/systemd/user, whatever XDG_CONFIG_HOME says).
# No root and nothing outside your home directory. Turn it off from the app
# (Tools ▸ Post While This Window Is Closed) or with:  socialscheduler --remove-timer
set -euo pipefail
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log(){ printf '\033[1;35m::\033[0m %s\n' "$*"; }
warn(){ printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }
die(){ printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }
[[ ${EUID:-$(id -u)} -eq 0 ]] && die "Run as your normal user, not root."
for candidate in "$SELF/../../tools/install-common.sh" "$SELF/install-common.sh"; do
  # shellcheck source=../../tools/install-common.sh
  if [[ -r "$candidate" ]]; then . "$candidate"; break; fi
done
command -v jaca_init >/dev/null 2>&1 || die "tools/install-common.sh not found."
jaca_init "$SELF" socialscheduler "just a... SOCIALscheduler" "$@"
command -v python3 >/dev/null || die "python3 not found."
PYRUN="python3"
if [[ -z "$JACA_REFERENCE" ]]; then
  python3 -c 'import PySide6' 2>/dev/null || die "PySide6 is not installed. Install it from your distro:
     Arch:                    sudo pacman -S --needed pyside6
     Mint / Ubuntu / Debian:  sudo apt install python3-pyside6.qtwidgets
     Fedora:                  sudo dnf install python3-pyside6"
  command -v secret-tool >/dev/null || warn "secret-tool (libsecret) is not installed, so there is no keyring to keep logins in. Install libsecret before connecting an account."
  log "Found PySide6 — using your system Python."
fi

log "Installing the app"
for f in socialscheduler.py scheduler_core.py connectors.py; do
  install -Dm644 "$SELF/$f" "$APPDIR/$f"
done
install -Dm644 "$SELF/icon-128.png" "$APPDIR/icon-128.png"

log "Installing the icon"
for sz in 32 48 64 128 256; do
  install -Dm644 "$SELF/icon-$sz.png" "$DATA/icons/hicolor/${sz}x${sz}/apps/socialscheduler.png"
done
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f "$DATA/icons/hicolor" 2>/dev/null || true
fi

log "Installing the launcher"
install -d "$BIN"
# The store is pinned to the session's data root here and in the timer's unit,
# so the window and the timer read the same posts (JAN-157: an agent run's
# XDG_DATA_HOME is a sandbox, so it is not left to the environment).
STORE="$DATA/justapps/socialscheduler"
cat > "$BIN/socialscheduler" <<LAUNCH
#!/usr/bin/env bash
export SOCIALSCHEDULER_HOME="\${SOCIALSCHEDULER_HOME:-$STORE}"
exec "$PYRUN" "$APPDIR/socialscheduler.py" "\$@"
LAUNCH
chmod 755 "$BIN/socialscheduler"

log "Installing the menu entry"
jaca_install_desktop_entry
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true

  # The background timer. Runs scheduler_core.py directly, not the window, so
  # a check every minute costs a Python start and a JSON read and no Qt.
  log "Installing the background timer (posts go out while the window is closed)"
  state="$(SOCIALSCHEDULER_HOME="$STORE" SOCIALSCHEDULER_UNIT_DIR="$XDGS_SYSTEMD_USER_DIR" "$PYRUN" -c 'import sys; sys.path.insert(0, sys.argv[1]); import scheduler_core as c; print(c.install_timer(sys.argv[2]))' \
           "$APPDIR" "$PYRUN $APPDIR/scheduler_core.py")" || state="could not be written"
  log "Background timer: $state"

  log 'Done. Open "just a... SOCIALscheduler" from your app menu, or run: socialscheduler'
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not on your PATH, so the menu entry works but the command will not." ;;
  esac
  log "To confirm it landed where your session looks:  bash $SELF/install.sh --check"
fi
