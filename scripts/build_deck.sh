#!/bin/sh
# Build docs/deck/BolDiary-pitch-deck.pdf from docs/deck/deck.md (pandoc, then headless Chrome).
set -eu
cd "$(dirname "$0")/.."
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
OUT="$HOME/.cache/boldiary-deck"
mkdir -p "$OUT"
pandoc docs/deck/deck.md -s --metadata pagetitle="BolDiary pitch deck" --css "file://$PWD/docs/deck/deck.css" -o "$OUT/deck.html"
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --user-data-dir="$OUT/chrome" \
  --print-to-pdf="$PWD/docs/deck/BolDiary-pitch-deck.pdf" "file://$OUT/deck.html"
