#!/bin/sh
# Builds the two Devanagari web fonts the page serves itself (no CDN, no external fonts).
#
# Sources (pinned commits; SIL Open Font License 1.1, the licence text is copied next to the fonts):
#   Regular  https://raw.githubusercontent.com/notofonts/notofonts.github.io/d14cc173a70dc57962ed2d4ad278fc9df83bf9f3/fonts/NotoSansDevanagari/full/ttf/NotoSansDevanagari-Regular.ttf
#            277680 bytes, git blob 648906659a6dddcd927a50f166dc1439fd805315
#   Bold     https://raw.githubusercontent.com/notofonts/notofonts.github.io/d14cc173a70dc57962ed2d4ad278fc9df83bf9f3/fonts/NotoSansDevanagari/full/ttf/NotoSansDevanagari-Bold.ttf
#            274920 bytes, git blob 3ad17d9955a210b0c050db3de81cc89bc8c8a518
#   Licence  https://raw.githubusercontent.com/notofonts/devanagari/7810f785f3e530048852cd14c226e8b3d3b4654f/OFL.txt
#            4386 bytes, git blob cd2cc5c94b4151933eba6ee508e3975274d6fa07
#
# Downloads land in $HOME/.cache/boldiary-fonts (Colima shares $HOME, not /tmp). Every file is checked
# with `git hash-object`; the script stops at the first mismatch. Output: app/static/fonts/*.woff2 and OFL.txt.
# Run from anywhere: sh scripts/make_fonts.sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT" # scripts/py reads the requirements files relative to the repository root
CACHE="$HOME/.cache/boldiary-fonts"
OUT="$ROOT/app/static/fonts"
FONTS_BASE="https://raw.githubusercontent.com/notofonts/notofonts.github.io/d14cc173a70dc57962ed2d4ad278fc9df83bf9f3/fonts/NotoSansDevanagari/full/ttf"
OFL_URL="https://raw.githubusercontent.com/notofonts/devanagari/7810f785f3e530048852cd14c226e8b3d3b4654f/OFL.txt"
UNICODES="U+0900-097F,U+200C-200D,U+25CC,U+0020,U+00A0,U+0030-0039,U+2013-2014,U+2018-201D,U+2022,U+2026,U+20B9"
MAX_WOFF2_BYTES=150000

mkdir -p "$CACHE" "$OUT"

# fetch NAME URL BLOB: download into the cache unless a file with the right blob hash is already there
fetch() {
  name=$1
  url=$2
  blob=$3
  target="$CACHE/$name"
  if [ -f "$target" ] && [ "$(git hash-object --no-filters "$target")" = "$blob" ]; then
    return 0
  fi
  curl --fail --silent --show-error --location --output "$target.part" "$url"
  got=$(git hash-object --no-filters "$target.part")
  if [ "$got" != "$blob" ]; then
    echo "make_fonts: $name has blob $got, expected $blob; keeping $target.part for inspection" >&2
    exit 1
  fi
  mv "$target.part" "$target"
}

fetch NotoSansDevanagari-Regular.ttf "$FONTS_BASE/NotoSansDevanagari-Regular.ttf" 648906659a6dddcd927a50f166dc1439fd805315
fetch NotoSansDevanagari-Bold.ttf "$FONTS_BASE/NotoSansDevanagari-Bold.ttf" 3ad17d9955a210b0c050db3de81cc89bc8c8a518
fetch OFL.txt "$OFL_URL" cd2cc5c94b4151933eba6ee508e3975274d6fa07

for weight in Regular Bold; do
  sh scripts/py pyftsubset "$CACHE/NotoSansDevanagari-$weight.ttf" \
    --unicodes="$UNICODES" \
    --layout-features='*' \
    --name-IDs='*' \
    --flavor=woff2 \
    --output-file="$OUT/NotoSansDevanagari-$weight.woff2"
  size=$(wc -c < "$OUT/NotoSansDevanagari-$weight.woff2")
  if [ "$size" -ge "$MAX_WOFF2_BYTES" ]; then
    echo "make_fonts: NotoSansDevanagari-$weight.woff2 is $size bytes, limit is $MAX_WOFF2_BYTES" >&2
    exit 1
  fi
  echo "make_fonts: NotoSansDevanagari-$weight.woff2 $size bytes"
done

cp "$CACHE/OFL.txt" "$OUT/OFL.txt"
echo "make_fonts: done"
