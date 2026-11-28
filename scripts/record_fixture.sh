#!/bin/sh
# usage: sh scripts/record_fixture.sh r01   (press q to stop)
set -eu
mkdir -p fixtures/real
exec ffmpeg -hide_banner -f avfoundation -i ":${MIC_INDEX:-0}" -ac 1 -ar 16000 -sample_fmt s16 "fixtures/real/$1.wav"
