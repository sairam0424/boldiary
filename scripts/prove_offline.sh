#!/bin/sh
# Proves the image serves its real main screen with no network at all.
# sh scripts/prove_offline.sh [IMAGE] [NAME]
# Last line "offline proof: N failures"; exit 0 iff N is 0.
set -u
IMAGE=${1:-boldiary:local}
NAME=${2:-boldiary-offline-$$}
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
STAGE=${GRADER_STAGE:-$(cat "$HERE/grader_stage" 2>/dev/null || echo skeleton)}
FAILS=0

cleanup() { docker rm -f "$NAME" >/dev/null 2>&1; }
trap cleanup EXIT
trap 'exit 130' INT TERM

pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; FAILS=$((FAILS + 1)); }
# ok LABEL cmd...: PASS when the command exits 0.
ok() { l=$1; shift; if "$@" >/dev/null 2>&1; then pass "$l"; else fail "$l"; fi; }
# no LABEL cmd...: PASS when the command exits non-zero.
no() { l=$1; shift; if "$@" >/dev/null 2>&1; then fail "$l"; else pass "$l"; fi; }
inc() { docker exec "$NAME" python -c "$1"; }

docker rm -f "$NAME" >/dev/null 2>&1
if ! docker run -d --name "$NAME" --network none --read-only --tmpfs /tmp:size=32m \
     --tmpfs /data:uid=10001,gid=10001 --cap-drop ALL "$IMAGE" >/dev/null; then
  fail "container starts"
  echo "offline proof: $FAILS failures"
  exit 1
fi

i=0
while [ "$i" -lt 120 ]; do
  if docker exec "$NAME" python -m app.healthcheck >/dev/null 2>&1; then break; fi
  i=$((i + 1))
  sleep 1
done

ok "1 healthcheck exits 0 offline" docker exec "$NAME" python -m app.healthcheck
no "2 no route to the internet (tcp 1.1.1.1:53)" inc "import socket; socket.create_connection(('1.1.1.1', 53), 3)"
no "3 no DNS (example.com)" inc "import socket; socket.getaddrinfo('example.com', 80)"
ok "4 readyz is 200 offline" docker exec "$NAME" python -m app.healthcheck --ready
ok "5 / carries data-boldiary" inc "import http.client, sys
c = http.client.HTTPConnection('127.0.0.1', 3000, timeout=5)
c.request('GET', '/')
r = c.getresponse()
sys.exit(0 if r.status == 200 and b'data-boldiary' in r.read() else 1)"

if [ "$STAGE" = full ]; then
  ok "6 python -m app.selftest exits 0" docker exec "$NAME" python -m app.selftest
  ok "7 selftest danger_bp: ok, danger.flag, match_ratio >= 0.6" inc "import http.client, json, sys
c = http.client.HTTPConnection('127.0.0.1', 3000, timeout=120)
c.request('GET', '/api/selftest?fixture=danger_bp')
d = json.loads(c.getresponse().read())
sys.exit(0 if d.get('ok') is True and d.get('danger', {}).get('flag') is True and d.get('match_ratio', 0) >= 0.6 else 1)"
else
  echo "STAGE skeleton: voice checks NOT run"
fi

echo "offline proof: $FAILS failures"
[ "$FAILS" -eq 0 ]
