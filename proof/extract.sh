#!/bin/sh
# Extract every frame a plan names. A frame name is VIDEOPREFIX_SECONDS, e.g.
# 20260601_040.50 is 40.5 s into the video whose file name starts 20260601.
# usage: extract.sh PLAN.json SAMPLEDIR OUTDIR
set -eu
plan=$1 samples=$2 out=$3
mkdir -p "$out"
grep -oE '[0-9]{8}_[0-9]{3}\.[0-9]{2}' "$plan" | sort -u | while read -r name; do
  [ -f "$out/$name.jpg" ] && continue
  video=$(ls "$samples/${name%_*}"-*)
  ffmpeg -nostdin -v error -y -ss "${name#*_}" -i "$video" -frames:v 1 \
    -vf scale=1280:-2 -pix_fmt yuvj420p -q:v 2 "$out/$name.jpg"
done
echo "frames: $(ls "$out" | wc -l)"
