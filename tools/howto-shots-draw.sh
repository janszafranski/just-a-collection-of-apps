#!/usr/bin/env bash
# howto-shots-draw.sh — retake GRAPHICartist's (apps/draw) How to pictures.
#
#   tools/howto-shots-draw.sh            # both themes, into apps/draw/howto/
#   tools/howto-shots-draw.sh OUTDIR     # somewhere else, to compare first
#
# The pictures are captured, not drawn (JAN-1006, after PAGEdesigner's JAN-998):
# `draw.py --howto-shots` stages each target named in HOWTO's `shots` — a tool on
# the rail, a panel, a menu open on an item — in a live window and photographs it,
# once per theme. So when the window changes, running this again is the whole of
# keeping them true, and tools/check-howto.py says when that is due.
#
# Offscreen, and in a throwaway HOME: the window must come up in its built-in
# layout, not in whatever layout the person running this left it in, and the
# run must not write to their settings or their theme file.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/apps/draw/howto}"
mkdir -p "$OUT"
SANDBOX="$(mktemp -d)"
trap 'rm -rf "$SANDBOX"' EXIT
rm -f "$OUT"/*.png
for theme in light dark; do
  HOME="$SANDBOX/$theme" XDG_CONFIG_HOME="$SANDBOX/$theme/.config" \
  XDG_DATA_HOME="$SANDBOX/$theme/.local/share" \
  JUSTA_THEME="$theme" JUSTA_GLASS=0 QT_QPA_PLATFORM=offscreen \
    python3 "$ROOT/apps/draw/draw.py" --no-assistant --howto-shots "$OUT"
done
# Smaller files, same pixels, where optipng is installed.
if command -v optipng >/dev/null 2>&1; then
  optipng -quiet -o2 "$OUT"/*.png
fi
printf 'howto-shots-draw: %s picture(s) in %s\n' "$(ls "$OUT"/*.png | wc -l)" "$OUT"
