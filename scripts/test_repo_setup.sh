#!/bin/sh
# Proves the commit hooks and the ignore rules do what Part 1B C14 and C18 need.
# Prints PASS or FAIL per case and a last line "repo setup: P passed, F failed".
set -u
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH='' cd -- "$HERE/.." && pwd)
# shellcheck source=/dev/null
. "$HERE/hackathon.conf"

P=0
F=0
pass() { P=$((P + 1)); echo "PASS $1"; }
fail() { F=$((F + 1)); echo "FAIL $1"; }

T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
R="$T/repo"
git init -q -b main "$R"
git -C "$R" config user.name "$EXPECTED_NAME"
git -C "$R" config user.email "$EXPECTED_EMAIL"
git -C "$R" config core.hooksPath "$ROOT/.githooks"

# expect_blocked LABEL MARKER ENV... -- git commit args: the commit must fail and print MARKER.
try_commit() {
  # usage: try_commit LABEL MARKER [VAR=value ...] -- args...
  label=$1; marker=$2; shift 2
  envs=""
  while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do envs="$envs $1"; shift; done
  shift
  # shellcheck disable=SC2086
  out=$(env $envs git -C "$R" commit --allow-empty "$@" 2>&1)
  rc=$?
  if [ -n "$marker" ]; then
    if [ "$rc" -ne 0 ] && printf '%s' "$out" | grep -q "$marker"; then pass "$label"; else fail "$label"; fi
  else
    if [ "$rc" -eq 0 ]; then pass "$label"; else fail "$label"; fi
  fi
}

try_commit "1 trailer is blocked" "BLOCKED: attribution" -- -m "chore: ok fine" -m "Co-Authored-By: x <x@y.z>"
try_commit "2 non-conventional subject is blocked" "BLOCKED: use type" -- -m "update stuff"
try_commit "3 wrong identity is blocked" "BLOCKED: wrong identity" GIT_AUTHOR_EMAIL=x@y.z -- -m "chore: ok fine"
try_commit "4 control: a clean commit succeeds" "" -- -m "chore: ok fine"

if git -C "$ROOT" check-ignore -q app/domain/data/lexicon.json; then
  fail "5 app/domain/data is not ignored"
else
  pass "5 app/domain/data is not ignored"
fi
if git -C "$ROOT" check-ignore -q data/x.db; then
  pass "6 /data/ is ignored"
else
  fail "6 /data/ is ignored"
fi
if git -C "$ROOT" check-ignore -q .env.example; then
  fail "7 .env.example is not ignored"
else
  pass "7 .env.example is not ignored"
fi

echo "repo setup: $P passed, $F failed"
[ "$F" -eq 0 ]
