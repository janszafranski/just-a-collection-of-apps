#!/usr/bin/env bash
# install.sh — just a... PAGEdesigner: design print documents by laying pages out,
# then export them as PDF (or an eBook). Works on ANY Linux: if PySide6 isn't
# already available it sets up a small private Python environment automatically
# (a one-off download — no distro packages to hunt for). Run as your normal user;
# nothing here needs root.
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
jaca_init "$SELF" pagecreator "just a... PAGEdesigner" "$@"

command -v python3 >/dev/null 2>&1 || die "python3 is not installed. On Mint/Ubuntu:  sudo apt install python3"

# ---- make sure PySide6 is available, provisioning it if need be -------------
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
     Fedora:                  sudo dnf install python3-pip
     Arch / CachyOS:          (already included with python)"
  fi
  rm -rf "$VENV"
  python3 -m venv "$VENV" || die "Could not create a Python environment at $VENV"
  "$VENV/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
  log "Downloading PySide6 (this can take a minute)…"
  if ! "$VENV/bin/python" -m pip install PySide6 beautifulsoup4; then
    rm -rf "$VENV"
    die "Could not download PySide6 with pip. Check your internet connection and try again, or
install it from your distribution instead, then re-run this installer:
     Mint / Ubuntu / Debian:  sudo apt install python3-pyside6.qtwidgets python3-bs4
     Fedora:                  sudo dnf install python3-pyside6 python3-beautifulsoup4
     Arch / CachyOS:          sudo pacman -S --needed pyside6 python-beautifulsoup4"
  fi
  "$VENV/bin/python" -c 'import PySide6' 2>/dev/null || die "PySide6 still won't import after install."
  PYRUN="$VENV/bin/python"
  log "Private environment ready."
fi

log "Installing the app"
install -Dm755 "$SELF/pagecreator.py" "$APPDIR/pagecreator.py"
install -Dm644 "$SELF/page_templates.py" "$APPDIR/page_templates.py"
install -Dm644 "$SELF/page_assets.py" "$APPDIR/page_assets.py"
install -Dm644 "$SELF/banner.png" "$APPDIR/banner.png"
for d in manual.pdf quickstart.pdf manual.html quickstart.html; do
  [[ -f "$SELF/$d" ]] && install -Dm644 "$SELF/$d" "$APPDIR/$d"
done
# The PagePlus X8 template catalogue — names, page sizes and colour schemes —
# and the 698 publications and preview JPEGs it indexes. Both have to be here
# for the Startup Assistant to offer the section; the catalogue on its own is
# an index of files that are not there, which is what shipped until 3 December.
install -Dm644 "$SELF/pageplus-templates.json" "$APPDIR/pageplus-templates.json"
jaca_install_asset_tree pageplus-templates
# And the reader that opens them. A .ppp is read for real, by the `serif`
# package, which until now meant "by a serif-linux checkout on this machine" —
# so on any machine but Jan's the templates installed above were a shelf of
# files this app could not open, and Open ▸ PagePlus/WebPlus asked for a folder
# that was not there. The reader travels with the app now; a checkout still
# wins where there is one (see WPP_READER_BUNDLED in pagecreator.py).
jaca_install_asset_tree serif-reader
# And what Serif installed with *itself*. A theme background, social icon or
# placeholder was linked rather than embedded: the publication holds an absolute
# C:\Program Files path and no pixels at all. 14 files, 292 KB, off Jan's own
# install media — see assets/theme-assets/README.md.
jaca_install_asset_tree theme-assets

# Bundled display/script fonts: keep a copy beside the app (so it loads them even
# where they aren't installed) and register them with the desktop for every app.
if compgen -G "$SELF/fonts/*.ttf" >/dev/null; then
  log "Installing the bundled fonts"
  install -d "$APPDIR/fonts"
  cp "$SELF/fonts/"*.ttf "$APPDIR/fonts/" 2>/dev/null || true
  [[ -f "$SELF/fonts/README.txt" ]] && cp "$SELF/fonts/README.txt" "$APPDIR/fonts/" 2>/dev/null || true
  FONTDIR="$DATA/fonts/just-a-pagedesigner"
  install -d "$FONTDIR"
  cp "$SELF/fonts/"*.ttf "$FONTDIR/" 2>/dev/null || true
  if [[ -z "$JACA_REFERENCE" ]]; then
    command -v fc-cache >/dev/null && fc-cache -f "$FONTDIR" >/dev/null 2>&1 || true
  fi
fi

# Jan's own licensed typefaces, installed into the session's font directory so
# every program sees them (assets/README.md). Shared by the whole suite, so any
# one app's installer puts them in place and the rest find them already there.
jaca_install_licensed_fonts

log "Installing the icon"
for sz in 32 48 64 128 256; do
  [[ -f "$SELF/icon-$sz.png" ]] && install -Dm644 "$SELF/icon-$sz.png" "$DATA/icons/hicolor/${sz}x${sz}/apps/pagecreator.png"
done
# Not for a reference build: these write a cache into the tree they are given,
# and --check would then compare that cache against your real one.
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f "$DATA/icons/hicolor" 2>/dev/null || true
fi

log "Installing the launcher command"
install -d "$BIN"
cat > "$BIN/pagecreator" <<LAUNCH
#!/usr/bin/env bash
exec "$PYRUN" "$APPDIR/pagecreator.py" "\$@"
LAUNCH
chmod 755 "$BIN/pagecreator"

log "Installing the menu entry and the .pagc and .ppp file types"
jaca_install_desktop_entry
install -Dm644 "$SELF/pagecreator-mime.xml" "$MIME/packages/pagecreator.xml"

# ---------------------------------------------------------------------------
# WHICH NAME A SERIF FILE TYPE GETS, so the next app in this collection does
# not have to guess (JAN-263). Two cases, one rule:
#
#   The machine's mime database already names the extension
#     -> use that name. .ppp, .wpp, .spp and .dpp are all `application/
#        x-serif-*`, registered by the serif-linux installer, and `pagecreator
#        .desktop` claims `application/x-serif-pageplus` because that is the
#        type a .ppp actually resolves to in Dolphin. Coining a second type
#        for the same extension would leave which one wins to glob weight.
#
#   Nothing names it
#     -> coin `application/vnd.serif.<format>`. That is why MOVIEeditor's
#        .mvp is `application/vnd.serif.movieplus` and not `x-serif-movieplus`:
#        no installer had claimed .mvp, so MOVIEeditor named it, and the
#        vendor tree is where a new type belongs. It stays as it is — renaming
#        it now would orphan Jan's 30 .mvp files and the default already set
#        for them.
#
# The type is DECLARED by serif-linux, not here, which is deliberate: two
# packages declaring one type is two places for the globs and the
# sub-class-of to drift apart. The issue that found this said to leave all
# four first-generation entries installed, so the declaration is there. If it
# ever is not, the warning below says so rather than failing silently.
# ---------------------------------------------------------------------------
PPP_TYPE=application/x-serif-pageplus

# A reference build registers nothing with the desktop: these write caches
# into the tree they are given, and xdg-mime would change your real default
# application to answer a question about which files are installed.
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v update-mime-database    >/dev/null && update-mime-database "$MIME" 2>/dev/null || true
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
  # Set the .ppp preference rather than leave it to desktop-file ordering:
  # `just a PAGEpublisher` claims it too, and with two handlers and nothing
  # stated, which one a double-click lands in is whatever the cache happened
  # to write first. PAGEdesigner is the one being brought up to PagePlus
  # parity, so it takes the default; PAGEpublisher stays installed and stays
  # one click away under "Open With".
  jaca_xdg_mime_default pagecreator.desktop application/x-pagecreator-site "$PPP_TYPE"
  if [[ -f "$MIME/globs2" ]] && ! grep -q ":$PPP_TYPE:" "$MIME/globs2"; then
    warn "Nothing on this machine registers $PPP_TYPE, so .ppp has no type to"
    warn "  associate. Install serif-linux (it declares it) or double-clicking a"
    warn "  .ppp will not reach PAGEdesigner. File ▸ Open still works."
  fi
fi

if [[ -z "$JACA_REFERENCE" ]]; then
  log "Done. Open \"just a... PAGEdesigner\" from your app menu, or run: pagecreator"
  # `command -v pagecreator` asks about this shell's PATH; what matters is
  # whether $BIN is on it, which is the same question without the detour
  # through whatever else happens to be named pagecreator.
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not on your PATH yet — the menu entry still works, or run it with:"
       warn "  $BIN/pagecreator" ;;
  esac
  log "To confirm it landed where your session looks:  bash $SELF/install.sh --check"
fi
