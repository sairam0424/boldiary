#!/bin/sh
# G9 check. Run bare: the exit status is the evidence. Usage: sh scripts/check_deck.sh [PDF]
PDF="${1:-docs/deck/BolDiary-pitch-deck.pdf}"
fail=0
[ -f "$PDF" ] || { echo "FAIL missing: $PDF"; exit 1; }
pages=$(pdfinfo "$PDF" | awk '/^Pages:/ { print $2 }')
size=$(wc -c < "$PDF" | tr -d ' ')
[ "$pages" -le 30 ] || { echo "FAIL pages=$pages (max 30)"; fail=1; }
[ "$size" -lt 10485760 ] || { echo "FAIL size=$size (max 10485759)"; fail=1; }
p=1
while [ "$p" -le "$pages" ]; do
  w=$(pdftotext -f "$p" -l "$p" "$PDF" - | wc -w | tr -d ' ')
  [ "$w" -ge 25 ] || { echo "FAIL page $p has $w words (min 25)"; fail=1; }
  p=$((p + 1))
done
text=$(pdftotext "$PDF" - | tr '\n' ' ')
total=$(printf '%s' "$text" | wc -w | tr -d ' ')
[ "$total" -ge 1500 ] || { echo "FAIL total words=$total (min 1500)"; fail=1; }
for h in "Problem" "Solution" "Who it is for" "Addressable market" "Third-party dependencies" "Go-to-market"; do
  case "$text" in *"$h"*) ;; *) echo "FAIL heading: $h"; fail=1 ;; esac
done
case "$text" in *'{{'*) echo "FAIL placeholder left"; fail=1 ;; esac
echo "pages=$pages size=$size words=$total"
exit "$fail"
