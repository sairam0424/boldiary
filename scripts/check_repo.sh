#!/bin/sh
# Repository checks the organiser's rules and Part 1B C14 and C18 imply.
# sh scripts/check_repo.sh [--only N]
# Prints "PASS n label" or "FAIL n label" per check and a last line "check_repo: P/8 passed".
# Exit 0 when every selected check passes, 1 otherwise. Env MIN_OWN_LINES (default 300).
set -u
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH='' cd -- "$HERE/.." && pwd)
# shellcheck source=/dev/null
. "$HERE/hackathon.conf"
cd "$ROOT" || exit 2

ATTR='co-authored-by|generated with|claude|anthropic'
ONLY=""
if [ "${1:-}" = "--only" ]; then
  ONLY=${2:-}
  case $ONLY in [1-8]) ;; *) echo "usage: check_repo.sh [--only 1-8]"; exit 2;; esac
elif [ $# -gt 0 ]; then
  echo "usage: check_repo.sh [--only 1-8]"
  exit 2
fi

P=0
F=0
RAN=0
report() { # report N LABEL STATUS(0 = pass)
  RAN=$((RAN + 1))
  if [ "$3" -eq 0 ]; then P=$((P + 1)); echo "PASS $1 $2"; else F=$((F + 1)); echo "FAIL $1 $2"; fi
}
wanted() { [ -z "$ONLY" ] || [ "$ONLY" = "$1" ]; }

check_1_own_lines() {
  min=${MIN_OWN_LINES:-300}
  n=$(git ls-files -- '*.py' '*.js' '*.html' '*.css' '*.sh' Dockerfile docker-compose.yml \
        ':(exclude)models' ':(exclude)fixtures' ':(exclude)app/static/fonts' |
      xargs cat | grep -cvE '^[[:space:]]*(#|//|$)')
  [ "$n" -ge "$min" ]
  report 1 "own lines $n (min $min)" $?
}

check_2_files() {
  ok=0
  for f in LICENSE NOTICE .env.example; do [ -s "$f" ] || ok=1; done
  if git ls-files | grep -qE '(^|/)\.env$'; then ok=1; fi
  report 2 "LICENSE, NOTICE, .env.example present; no tracked .env" $ok
}

check_3_port() {
  grep -qF '"3000:3000"' docker-compose.yml
  report 3 "compose publishes the literal port 3000:3000" $?
}

check_4_identity() {
  want="$EXPECTED_NAME <$EXPECTED_EMAIL>|$EXPECTED_NAME <$EXPECTED_EMAIL>"
  got=$(git log --all --format='%an <%ae>|%cn <%ce>' | sort -u)
  first=$(git log --all --format=%at | sort -n | head -n 1)
  ok=0
  [ "$got" = "$want" ] || ok=1
  [ -n "$first" ] && [ "$first" -ge "$HACK_START_EPOCH" ] || ok=1
  report 4 "single identity and no commit before the hackathon window" $ok
}

check_5_history_text() {
  n=$(git log --all --format=%B | grep -ciE "$ATTR")
  [ "$n" = "0" ]
  report 5 "no attribution words in commit messages ($n hits)" $?
}

check_6_tracked_text() {
  hits=$(git grep -IilE "$ATTR" -- . ':(exclude).githooks' ':(exclude)scripts/check_repo.sh' ':(exclude)scripts/test_repo_setup.sh')
  [ -z "$hits" ]
  rc=$?
  [ "$rc" -eq 0 ] || echo "      $hits"
  report 6 "no attribution words in tracked files" $rc
}

check_7_domain_data() {
  if git ls-files --error-unmatch app/domain/beneficiaries.py >/dev/null 2>&1; then
    n=$(git ls-files app/domain/data | wc -l | tr -d ' ')
    [ "$n" = "3" ]
    report 7 "app/domain/data has $n tracked files (want 3)" $?
  else
    report 7 "domain data files (before T10)" 0
  fi
}

check_8_no_piper_import() {
  hits=$(grep -rnE '^[[:space:]]*(import|from)[[:space:]]+piper' app --include='*.py')
  [ -z "$hits" ]
  report 8 "app/ never imports piper" $?
}

for n in 1 2 3 4 5 6 7 8; do
  if wanted "$n"; then
    case $n in
      1) check_1_own_lines;; 2) check_2_files;; 3) check_3_port;; 4) check_4_identity;;
      5) check_5_history_text;; 6) check_6_tracked_text;; 7) check_7_domain_data;; 8) check_8_no_piper_import;;
    esac
  fi
done

echo "check_repo: $P/8 passed"
[ "$F" -eq 0 ]
