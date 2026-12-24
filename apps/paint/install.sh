#!/usr/bin/env bash
# install.sh — just a... PAINTcanvas: a layer-based photo and image editor. Run as your normal user.#
#   install.sh            install or upgrade
#   install.sh --where    print the destinations and where each came from
#   install.sh --check    report whether the install matches this checkout, and
#                         whether it is where your session will find it
set -euo pipefail
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log(){ printf '\033[1;35m::\033[0m %s\n' "$*"; }
warn(){ printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }
die(){ printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }
[[ ${EUID:-$(id -u)} -eq 0 ]] && die "Run as your normal user, not root."
# BIN / DATA / APPS / APPDIR come from the SESSION, not from this shell — see
# tools/install-common.sh for the /tmp sandbox this replaces (JAN-157).
for candidate in "$SELF/../../tools/install-common.sh" "$SELF/install-common.sh"; do
  # shellcheck source=../../tools/install-common.sh
  if [[ -r "$candidate" ]]; then . "$candidate"; break; fi
done
command -v jaca_init >/dev/null 2>&1 || die "tools/install-common.sh not found."
jaca_init "$SELF" paint "just a... PAINT" "$@"
command -v python3 >/dev/null || die "python3 not found."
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
  if ! "$VENV/bin/python" -m pip install PySide6 Pillow numpy; then
    rm -rf "$VENV"
    die "Could not download with pip. Check your internet and try again, or install from your
distro and re-run:  apt install python3-pyside6.qtwidgets  /  dnf install python3-pyside6  /  pacman -S pyside6"
  fi
  "$VENV/bin/python" -c 'import PySide6' 2>/dev/null || die "PySide6 still won't import after install."
  PYRUN="$VENV/bin/python"
  log "Private environment ready."
fi
# --- the two optional wheels ------------------------------------------------
# OpenCV gives the Smart Mask tool its sharpest (grabCut) cut-out edges, and
# rawpy is LibRaw, which is what Import Raw develops a camera raw file with
# (File > Import Raw…, guide ch. 4 p. 38). Both are OPTIONAL and neither ever
# aborts the install: Smart Mask falls back to NumPy, and without rawpy a
# .dng/.cr2/.nef still opens wherever Qt's own raw plugin is present, just at
# the decoder's defaults with none of the dialog's white balance, exposure,
# highlight recovery, noise reduction or output format — and the app says so in
# the status bar. Which decoder and why is in docs/RAW-DECODER.md. Each wheel
# needs no compiler. A --check reference build downloads nothing, so it skips
# all of this.
#
# WHERE THEY GO IS NOT A FREE CHOICE (JAN-926). Every current Arch, Fedora and
# Debian-13 marks the system Python "externally managed", so a
# `python3 -m pip install` against it refuses with PEP 668 —
# `error: externally-managed-environment` — before it ever reaches the network.
# That is how Jan's own install came to have neither decoder while this script
# said "(offline?)" on a machine that was online: the failure was swallowed and
# then described as the one thing it was not. So: try the interpreter the app
# will run, and if pip refuses to write to it, put the optional wheels in a
# private environment built with --system-site-packages instead — the system
# PySide6, Pillow and NumPy still import from there, and only these wheels are
# added on top. The launcher written below runs $PYRUN, so moving it is what
# makes `import rawpy` true for the INSTALLED app and not merely for this
# script. Anything else that goes wrong is reported in pip's own words.
if [[ -z "$JACA_REFERENCE" ]]; then
  # Removed at the end of this block and NOT from an EXIT trap: jaca_init
  # already holds the one EXIT trap in this script, the one that stamps
  # .installed-from beside the payload, and a second `trap ... EXIT` here
  # replaces it rather than adding to it — measured, as a sandbox install that
  # came out with no stamp and a --check that then said the install predated
  # stamping. tools/install-common.sh says so where it sets it.
  PIP_LOG="$(mktemp "${TMPDIR:-/tmp}/jaca-paint-pip.XXXXXX")"

  # Point PYRUN at a private environment that pip will write to, keeping the
  # system packages visible. Non-zero, having said why, when there isn't one.
  optional_venv() {
    if [[ "$PYRUN" == "$VENV/bin/python" ]]; then return 0; fi
    # The launcher is about to run whatever this leaves in PYRUN, so that
    # interpreter has to be able to start the app. --system-site-packages is
    # what makes the system PySide6 visible from inside the environment, and
    # importing it is the check that it really is.
    if [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c 'import PySide6' >/dev/null 2>&1; then
      PYRUN="$VENV/bin/python"
      log "Using the private environment already set up for the optional pieces."
      return 0
    fi
    # Only ever reached with PYRUN as the system python, i.e. the app is NOT
    # running out of this directory, so a leftover that cannot import PySide6
    # is a broken one and replacing it costs nothing.
    rm -rf "$VENV"
    if ! python3 -m venv --system-site-packages "$VENV" >>"$PIP_LOG" 2>&1; then
      warn "Could not create a Python environment at $VENV."
      return 1
    fi
    if ! "$VENV/bin/python" -c 'import PySide6' >/dev/null 2>&1; then
      warn "$VENV cannot see your system PySide6, so the app would not start from it."
      return 1
    fi
    PYRUN="$VENV/bin/python"
    log "Private environment ready (your system PySide6, Pillow and NumPy are still the ones in use)."
    return 0
  }

  # add_optional <import name> <wheel> <starting> <done> <what is lost without it>
  add_optional() {
    local probe="$1" wheel="$2" starting="$3" done_msg="$4" without="$5"
    if "$PYRUN" -c "import $probe" >/dev/null 2>&1; then return 0; fi
    # An earlier run may already have put it in the private environment. Moving
    # to that is the whole job; asking pip about it again would fail on a
    # re-run with no network and print a page of nothing-is-wrong.
    if [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c "import $probe" >/dev/null 2>&1 \
       && optional_venv && "$PYRUN" -c "import $probe" >/dev/null 2>&1; then
      return 0
    fi
    log "$starting"
    if "$PYRUN" -m pip install "$wheel" >"$PIP_LOG" 2>&1; then
      log "$done_msg"
      return 0
    fi
    if grep -q 'externally-managed-environment' "$PIP_LOG"; then
      log "pip will not install into your system Python (PEP 668: externally-managed-environment) — putting it in a private environment instead."
      if optional_venv && "$PYRUN" -m pip install "$wheel" >"$PIP_LOG" 2>&1; then
        log "$done_msg"
        return 0
      fi
    fi
    warn "$wheel did not install — $without"
    warn "pip said:"
    grep -v '^[[:space:]]*$' "$PIP_LOG" | tail -n 6 | sed 's/^/     /' >&2
    warn "Re-run this installer once that is sorted:  bash $SELF/install.sh"
    return 0
  }

  add_optional cv2 opencv-python-headless \
    "Adding OpenCV for the sharpest Smart Mask edges (optional — safe to skip)…" \
    "OpenCV ready." \
    "Smart Mask will use its built-in NumPy fallback."
  add_optional rawpy rawpy \
    "Adding rawpy for camera raw (Import Raw) (optional — safe to skip)…" \
    "Raw decoder ready." \
    "Import Raw will ask for it when you use it."
  rm -f "$PIP_LOG"
fi
log "Installing the app"
install -Dm755 "$SELF/paint.py" "$DATA/paint/paint.py"
# The organiser mode. Beside paint.py and not in it (docs/ORGANISER-DESIGN.md
# part 5), the same way pagecreator.py imports page_templates.py — one app and
# one installer, which is AC 5 of JAN-829. Three files since JAN-893, because
# part 5's own threshold said so: organiser.py is the name paint.py imports and
# re-exports the other two, organiser_store.py is the catalogue, the scanner and
# the files, organiser_view.py is the Library and its widgets. All three, or the
# app starts and the Browse your photos button raises ImportError.
install -Dm644 "$SELF/organiser.py" "$DATA/paint/organiser.py"
install -Dm644 "$SELF/organiser_store.py" "$DATA/paint/organiser_store.py"
install -Dm644 "$SELF/organiser_view.py" "$DATA/paint/organiser_view.py"
# The How to pictures (JAN-1008), read from beside the program. Replaced whole, so
# a picture a later version no longer takes is not left behind.
rm -rf "$DATA/paint/howto"
install -d "$DATA/paint/howto"
install -m644 "$SELF/howto/"*.png "$DATA/paint/howto/"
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
install -Dm644 "$SELF/banner.png" "$DATA/paint/banner.png"
for d in manual.pdf quickstart.pdf manual.html quickstart.html; do
  [[ -f "$SELF/$d" ]] && install -Dm644 "$SELF/$d" "$DATA/paint/$d"
done
# The reader that opens a Serif PhotoPlus .Spp. A pre-X3 PhotoPlus image is an OLE2
# compound file, not something QImage can read, so without this the app cannot open one —
# which is how a .spp used to arrive as a blank canvas (JAN-271). Same arrangement as
# PAGEdesigner and WEBcreator: a serif-linux checkout wins where there is one, this copy
# is what a fresh install and the Windows .exe have (see SPP_READER_BUNDLED in paint.py).
jaca_install_asset_tree serif-reader
# Jan's own licensed typefaces, installed into the session's font directory so
# every program sees them (assets/README.md). Shared by the whole suite, so any
# one app's installer puts them in place and the rest find them already there.
jaca_install_licensed_fonts

log "Installing the icon"
for sz in 32 48 64 128 256; do
  [[ -f "$SELF/icon-$sz.png" ]] && install -Dm644 "$SELF/icon-$sz.png" "$DATA/icons/hicolor/${sz}x${sz}/apps/paint.png"
done
# Not for a reference build: these write a cache into the tree they are given,
# and --check would then compare that cache against your real one.
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f "$DATA/icons/hicolor" 2>/dev/null || true
fi
log "Installing the launcher"
install -d "$BIN"
cat > "$BIN/paint" <<LAUNCH
#!/usr/bin/env bash
exec "$PYRUN" "$APPDIR/paint.py" "\$@"
LAUNCH
chmod 755 "$BIN/paint"
# ---------------------------------------------------------------------------
# THE .spp FILE TYPE. The rule for which name a Serif type gets is written out
# in apps/pagecreator/install.sh (JAN-263): the mime database already names
# .spp, so use the name it already has rather than coining a second one and
# leaving which wins to glob weight. The type is DECLARED by serif-linux, not
# here, for the same reason it is for .ppp and .wpp — two packages declaring
# one type is two places for the globs to drift apart. The warning below says
# so rather than failing silently when nothing declares it.
#
# WHICH APPLICATION OPENS ONE is a separate question, and this installer does
# NOT answer it. `just a... PHOTOeditor` has opened Jan's .Spp files since
# JAN-101 — it converts one to OpenRaster and hands it to Krita, where his
# edits then live — and merely claiming a type can take it: adding
# `application/x-serif-webplus` to WEBcreator moved Jan's 12 WebPlus sites off
# `just a WEBwriter` without anyone choosing that, which is the whole reason
# jaca_mime_default exists. So whatever opens a .spp today keeps opening one,
# and PAINTcanvas arrives under "Open With". One command switches it over:
#
#   xdg-mime default paint.desktop application/x-serif-photoplus
#
# and this will not undo it: on the next run that is what the query returns
# and it is written straight back.
SPP_TYPE=application/x-serif-photoplus
SPP_WAS=""
[[ -n "$JACA_REFERENCE" ]] || SPP_WAS="$(jaca_mime_default "$SPP_TYPE")"

log "Installing the menu entry and the .spp file type"
jaca_install_desktop_entry
if [[ -z "$JACA_REFERENCE" ]]; then
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true

  if [[ -n "$SPP_WAS" ]]; then
    jaca_xdg_mime_default "$SPP_WAS" "$SPP_TYPE"
    if [[ "$SPP_WAS" != paint.desktop ]]; then
      log "A .spp still opens in ${SPP_WAS%.desktop}; PAINTcanvas is under \"Open With\""
    fi
  fi

  if [[ -f "$MIME/globs2" ]] && ! grep -q ":$SPP_TYPE:" "$MIME/globs2"; then
    warn "Nothing on this machine registers $SPP_TYPE, so .spp has no type to"
    warn "  associate. Install serif-linux (it declares it) or a .spp will not offer"
    warn "  PAINTcanvas. File ▸ Open still works."
  fi
fi
if [[ -z "$JACA_REFERENCE" ]]; then
  log 'Done. Open "just a... PAINT" from your app menu, or run: paint'
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not on your PATH, so the menu entry works but the command will not." ;;
  esac
  log "To confirm it landed where your session looks:  bash $SELF/install.sh --check"
fi
