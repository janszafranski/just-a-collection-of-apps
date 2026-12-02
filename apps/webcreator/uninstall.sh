#!/usr/bin/env bash
# uninstall.sh — remove just a... WEBcreator, its launcher, its menu entry and
# the .webc file type. Your sites are your own files and are never touched;
# --purge additionally drops the app's saved window state and settings.
set -euo pipefail
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log()  { printf '\033[1;36m::\033[0m %s\n' "$*"; }
[[ ${EUID:-$(id -u)} -eq 0 ]] && { echo "Run as your normal user, not root." >&2; exit 1; }

# Resolved from the SESSION, like install.sh and for the same reason. Run by an
# agent — whose $HOME and $XDG_DATA_HOME are a /tmp sandbox — this removed
# nothing at all, from directories that had never existed, and said "Done"
# (JAN-157).
for candidate in "$SELF/../../tools/xdg-session-paths.sh" "$SELF/xdg-session-paths.sh"; do
  # shellcheck source=../../tools/xdg-session-paths.sh
  if [[ -r "$candidate" ]]; then . "$candidate"; break; fi
done
command -v xdg_session_paths_resolve >/dev/null 2>&1 \
  || { echo "tools/xdg-session-paths.sh not found beside this script." >&2; exit 1; }
xdg_session_paths_resolve

BIN="$XDGS_BIN_DIR"
DATA="$XDGS_DATA_HOME"
APPS="$DATA/applications"
MIME="$DATA/mime"
PURGE=0; [[ "${1:-}" == "--purge" ]] && PURGE=1

log "Removing from:"
xdg_session_paths_report

log "Removing the app and its launcher"
rm -f "$BIN/webcreator"
rm -f "$DATA/webcreator/webcreator.py" "$DATA/webcreator/webcreator.py.bak" \
      "$DATA/webcreator/test_webplus_import.py" "$DATA/webcreator/serif-templates.json"
rm -rf "$DATA/webcreator/__pycache__"
# Leave the directory if anything else is in it (a git checkout of the app, say).
rmdir "$DATA/webcreator" 2>/dev/null || true

log "Removing the menu entry and the .webc file type"
rm -f "$APPS/webcreator.desktop" "$MIME/packages/webcreator.xml"
command -v update-mime-database    >/dev/null && update-mime-database "$MIME" 2>/dev/null || true
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true

if [[ $PURGE -eq 1 ]]; then
  # The config and state roots the app itself writes under, which in Jan's
  # session is ~/.config-ii and not ~/.config — purging the wrong one leaves
  # the settings exactly where they were and reports them gone.
  log "Purging saved settings and window state from $XDGS_CONFIG_HOME"
  rm -f "$XDGS_CONFIG_HOME/justawebcreator/"*.conf
  rmdir "$XDGS_CONFIG_HOME/justawebcreator" 2>/dev/null || true
  rm -f "$XDGS_STATE_HOME/WEBcreatorstaterc"
fi

log "Done. Your .webc sites and anything you published are untouched."
