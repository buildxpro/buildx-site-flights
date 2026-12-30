#!/bin/sh
# Three repeated reader runs over every benchmark visit. Run from the repo root with
# SITEFLIGHTS_API_BASE, SITEFLIGHTS_API_KEY and SITEFLIGHTS_MODEL set:
#   sh bench/run_reader.sh PROJECTSDIR [WALL-PREFIX]
# PROJECTSDIR is WORKDIR/projects from bench/build.sh. Run again to fill gaps.
set -eu
projects=$1 only=${2:-}

# The saved requests and features are what gets read and scored. They must be the
# ones this build made: check all of them before the first call.
mkdir -p bench/results/requests bench/results/features
while read -r wall month; do
  for pair in "$projects/$wall/visits/$month/request/request.json:requests" \
              "$projects/../features/$wall-$month.json:features"; do
    built=${pair%:*} saved=bench/results/${pair##*:}/$wall-$month.json
    if [ ! -e "$saved" ]; then
      cp "$built" "$saved"
    elif ! cmp -s "$built" "$saved"; then
      echo "$saved is from another build than $built." >&2
      echo "Move bench/results away to start a new measurement." >&2
      exit 1
    fi
  done
done <"$projects/visits.txt"
for run in ${RUNS:-1 2 3}; do
  mkdir -p "bench/results/run$run"
  while read -r wall month; do
    case $wall in "$only"*) ;; *) continue ;; esac
    echo "== run $run $wall $month"
    python3 reader/read.py "bench/results/requests/$wall-$month.json" \
      --crops "$projects/$wall/visits/$month/request" \
      --out "bench/results/run$run/$wall-$month.json"
  done <"$projects/visits.txt"
done
