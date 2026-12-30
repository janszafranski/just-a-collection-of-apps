#!/usr/bin/env bash
# sync-pagedesigner-guide.sh — publish PAGEdesigner's rebuilt guide on the site (JAN-1110).
#
#   tools/sync-pagedesigner-guide.sh [PAGEDESIGNER_CHECKOUT]
#
# Copies the User Guide and Quick Start that `guidegen` writes into the
# rebuild's docs/guide/ — HTML and PDF, the files Help ▸ User Guide opens — to
# docs/manual/pagedesigner/, which pagedesigner.html links to. Run it after a
# PAGEdesigner change that regenerates the guide lands, and commit the result.
# Default checkout: /home/jan/src/pagedesigner, at whatever it has checked out,
# so bring that to origin/main first.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
src="${1:-/home/jan/src/pagedesigner}/docs/guide"
dst="$root/docs/manual/pagedesigner"
for f in manual.html manual.pdf quickstart.html quickstart.pdf; do
    [[ -s "$src/$f" ]] || { echo "sync-pagedesigner-guide.sh: no $src/$f" >&2; exit 1; }
done
mkdir -p "$dst"
cp "$src"/{manual,quickstart}.{html,pdf} "$dst/"
echo "sync-pagedesigner-guide.sh: $src -> $dst"
