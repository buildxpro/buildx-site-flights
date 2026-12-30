#!/bin/sh
# Footage to crops. Run from the repo root with `blood`, `ffmpeg` and python3 on PATH:
#   sh bench/build.sh SAMPLEDIR WORKDIR
# Writes WORKDIR/projects (with request folders) and WORKDIR/features.
set -eu
samples=$1 work=$2
rm -rf "$work/projects" "$work/features"
mkdir -p "$work/frames" "$work/features" target
for plan in proof/walls-a.json proof/walls-abc.json bench/walls-grid.json; do
  sh proof/extract.sh "$plan" "$samples" "$work/frames"
done
(cd engine && blood build --release -o ../target/siteflights)
python3 bench/make_projects.py "$work/frames" "$work/projects"
while read -r wall month; do
  ./target/siteflights request "$work/projects/$wall" "$month" >/dev/null
  ./target/siteflights cells "$work/projects/$wall" "$month" "$work/features/$wall-$month.json" >/dev/null
done <"$work/projects/visits.txt"
