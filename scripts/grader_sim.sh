#!/bin/sh
# Simulates the organiser's check on a fresh clone of the COMMITTED tree. Uncommitted work is not tested.
# sh scripts/grader_sim.sh [--url GIT_URL] [--public OWNER/REPO] [--no-cold] [--keep] [--stage skeleton|full]
# Exit 0 pass, 1 failures, 2 usage or missing tool, 3 port busy. First line HEAD=<sha>, last line TOTAL failures: N.
if [ -n "${ZSH_VERSION:-}" ]; then emulate sh; fi
set -u
PORT=3000; MARK='data-boldiary="main"'; SVC=boldiary; IMG=boldiary:local
URL=""; PUB=""; STAGE=""; COLD=1; KEEP=0; FAILS=0; BUILD_T=${BUILD_T:-900}; UP_T=${UP_T:-300}; T0=$(date +%s)
while [ $# -gt 0 ]; do
  case $1 in --url) URL=$2; shift;; --public) PUB=$2; shift;; --stage) STAGE=$2; shift;;
    --no-cold) COLD=0;; --keep) KEEP=1;; *) echo "bad arg: $1"; exit 2;; esac
  shift
done
for t in git docker curl jq; do command -v "$t" >/dev/null 2>&1 || { echo "missing tool: $t"; exit 2; }; done
docker info >/dev/null 2>&1 || { echo "docker daemon unreachable"; exit 2; }
curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$PORT/"; rc=$?
[ "$rc" -eq 7 ] || { echo "port $PORT busy: run docker compose down in the dev checkout"; exit 3; }
case $(uname -s) in Darwin) B=$HOME/.cache/boldiary-grader;; *) B=${RUNNER_TEMP:-/tmp}/boldiary-grader;; esac  # Colima shares $HOME, not /tmp
mkdir -p "$B" && W=$(mktemp -d "$B/run.XXXXXX") || exit 2
R=$W/repo; P=bdgrader$$; DC=$W/dc
say() { printf '[%4ss] %s\n' "$(( $(date +%s) - T0 ))" "$*"; }
bad() { say "FAIL $*"; FAILS=$((FAILS + 1)); }
chk() { l=$1; shift; if "$@" >"$W/last.out" 2>&1; then say "PASS $l"; else bad "$l"; tail -5 "$W/last.out" | sed 's/^/      /'; fi; }
tmo() { s=$1; shift; if command -v timeout >/dev/null 2>&1; then timeout "$s" "$@"; elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$s" "$@"; else "$@"; fi; }
{ echo '#!/bin/sh'; echo "cd '$R' || exit 2"
  echo "exec env -i PATH='$PATH' HOME='$HOME' ${DOCKER_HOST:+DOCKER_HOST='$DOCKER_HOST'} docker compose -p '$P' \"\$@\""; } >"$DC"
chmod +x "$DC"
# down --rmi all also removes a dev build's boldiary:local tag: the price of a clean run
cleanup() { [ -x "$DC" ] && "$DC" down -v --remove-orphans --rmi all >/dev/null 2>&1
  docker rm -f "$P-off" >/dev/null 2>&1
  if [ "$KEEP" = 0 ]; then case $W in "$B"/run.*) rm -rf "$W";; esac; fi; }
trap cleanup EXIT; trap 'exit 130' INT TERM

web_checks() { U=http://127.0.0.1:$PORT
  code=$(curl -s --max-time 10 -o "$W/index.html" -w '%{http_code} %{content_type}' "$U/")
  chk "GET / is 200 html" sh -c "echo '$code' | grep -qi '^200 text/html'"
  curl -sI --max-time 10 "$U/" >"$W/head.txt"  # a probe such as curl -I or wget --spider sends HEAD
  chk "HEAD / is 200 html" sh -c "head -n 1 '$W/head.txt' | grep -Eq '^HTTP/[0-9.]+ 200' && grep -qi '^content-type: text/html' '$W/head.txt'"
  chk "main-screen marker" grep -q "$MARK" "$W/index.html"
  chk "title" grep -q '<title>BolDiary' "$W/index.html"
  chk "mic button" grep -q 'id="mic-button"' "$W/index.html"
  chk "body over 2 KB" test "$(wc -c <"$W/index.html" | tr -d ' ')" -gt 2048
  for a in $(grep -oE '(src|href)="/[^"]+"' "$W/index.html" | cut -d'"' -f2); do
    chk "asset $a" curl -fsS --max-time 10 -o /dev/null "$U$a"; done
  chk "/healthz" curl -fsS --max-time 5 "$U/healthz"; }
selftest() { curl -fsS --max-time 120 "http://127.0.0.1:$PORT/api/selftest?fixture=$1" >"$W/st_$1.json" &&
  jq -e --argjson d "$2" '.ok==true and .keys_required==false and .danger.flag==$d and .match_ratio>=0.6 and .tts.wav_ok==true and .tts.bytes>20000 and (.stt.transcript|length)>8' "$W/st_$1.json"; }
run_stack() { say "== build and up (cold=$COLD, stage=$STAGE)"
  if [ "$COLD" = 1 ]; then tmo "$BUILD_T" "$DC" build --no-cache --pull >"$W/build.log" 2>&1 || { bad "cold build"; tail -30 "$W/build.log"; return 1; }; fi
  t=$(date +%s)
  if tmo $((BUILD_T + UP_T)) "$DC" up --build -d --wait --wait-timeout "$UP_T" >"$W/up.log" 2>&1
  then say "PASS up --wait in $(( $(date +%s) - t ))s"
  else bad "up"; tail -30 "$W/up.log"; "$DC" logs --no-color --tail 60; return 1; fi
  CID=$("$DC" ps -q "$SVC")
  chk "health is healthy" test "$(docker inspect -f '{{.State.Health.Status}}' "$CID")" = healthy
  chk "zero restarts, no OOM" test "$(docker inspect -f '{{.RestartCount}}{{.State.OOMKilled}}' "$CID")" = 0false
  chk "readyz via healthcheck --ready" "$DC" exec -T "$SVC" python -m app.healthcheck --ready
  web_checks
  if [ "$STAGE" = full ]; then
    chk "selftest danger fixture" selftest danger_bp true
    chk "selftest follow-up fixture" selftest followup_corrected false
    chk "transcripts differ" test "$(jq -r .stt.transcript "$W/st_danger_bp.json")" != "$(jq -r .stt.transcript "$W/st_followup_corrected.json")"
  else say "STAGE skeleton: voice checks NOT run"; fi
  say "INFO image bytes $(docker image inspect -f '{{.Size}}' "$IMG"), memory $(docker stats --no-stream --format '{{.MemUsage}}' "$CID")"
  "$DC" down -v --remove-orphans >/dev/null 2>&1
  chk "down leaves nothing" test -z "$(docker ps -aq --filter "label=com.docker.compose.project=$P")"; }

DIRTY=""; [ -n "$URL" ] || DIRTY=$(git status --porcelain)
if [ -n "$URL" ]; then GIT_TERMINAL_PROMPT=0 git clone -q "$URL" "$R"
else git clone -q --no-hardlinks "$(git rev-parse --show-toplevel)" "$R"; fi || { echo "FAIL clone"; echo "TOTAL failures: 1"; exit 1; }
echo "HEAD=$(git -C "$R" rev-parse HEAD)"
[ -z "$DIRTY" ] || say "WARN uncommitted changes are NOT under test"
[ -n "$STAGE" ] || STAGE=$(cat "$R/scripts/grader_stage" 2>/dev/null || echo skeleton)
case $STAGE in skeleton|full) ;; *) echo "bad stage: $STAGE"; exit 2;; esac
chk "no .env in fresh clone" test ! -e "$R/.env"
chk "compose config valid (clean env)" "$DC" config -q
chk "repo checks" sh -c "cd '$R' && sh scripts/check_repo.sh"
if run_stack; then chk "offline proof" env GRADER_STAGE="$STAGE" sh "$R/scripts/prove_offline.sh" "$IMG" "$P-off"; fi
if [ -n "$PUB" ]; then
  [ "$STAGE" = full ] || bad "stage is skeleton: the public check needs full"
  chk "GitHub API 200" test "$(curl -s -o "$W/gh.json" -w '%{http_code}' "https://api.github.com/repos/$PUB")" = 200
  chk "public, licence, 5+ topics, default branch main" jq -e '.private==false and .license!=null and (.topics|length)>=5 and .default_branch=="main"' "$W/gh.json"
  chk "unauthenticated HEAD equals local HEAD" test "$(GIT_TERMINAL_PROMPT=0 git ls-remote "https://github.com/$PUB.git" HEAD | cut -f1)" = "$(git -C "$R" rev-parse HEAD)"
fi
echo "TOTAL failures: $FAILS"; exit $((FAILS > 0))
