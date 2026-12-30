#!/bin/sh
# Regenerates the proof from the footage: frames, numbers and pictures.
# usage (from the repo root, with `blood` and `ffmpeg` on PATH):
#   sh proof/run.sh SAMPLEDIR WORKDIR
# Pictures and tables land in SAMPLEDIR/proof. Footage: "Okiem Gregora".
set -eu
samples=$1 work=$2
out=$samples/proof
mkdir -p "$work/fr" "$out" target
(cd engine && blood build --release -o ../target/siteflights)

for plan in end-block:walls-a wide:walls-abc; do
  name=${plan%:*} file=proof/${plan#*:}.json
  sh proof/extract.sh "$file" "$samples" "$work/fr"
  ./target/siteflights proof "$file" "$work/fr" "$out/$name" >"$out/$name.log"
  cp "$file" "$out/$name-corners.json"
  echo "== $name"
  cat "$out/$name/summary.md" "$out/$name/drift.md"
done

# The wide wall behind netting in July: the right answer is a refusal.
: >"$out/netted.log"
corners=$(grep -o '"frame": *"20260601_040.00", *"corners": *\[[^]]*\]' proof/walls-abc.json | sed 's/.*\[//; s/\]//; s/ //g')
for t in 040.00 041.00 042.00 042.50 043.00 043.50 044.00 045.00; do
  if [ ! -f "$work/fr/20260728_$t.jpg" ]; then
    video=$(ls "$samples"/20260728-*)
    ffmpeg -nostdin -v error -y -ss "$t" -i "$video" -frames:v 1 \
      -vf scale=1280:-2 -pix_fmt yuvj420p -q:v 2 "$work/fr/20260728_$t.jpg"
  fi
  ./target/siteflights lineup "$work/fr/20260601_040.00.jpg" "$corners" "$work/fr/20260728_$t.jpg" >>"$out/netted.log"
done
echo "== netted July against the June wide wall: accepted $(grep -c 'Accepted' "$out/netted.log" || true) of 8"

# Side-by-side sheets. The credit goes on every one.
font=$(fc-match -f '%{file}' sans)
credit="drawtext=fontfile=$font:text='Footage\: Okiem Gregora':x=w-tw-8:y=h-th-8:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.7"
sheet() { # sheet OUT WIDTH HEIGHT IN...
  to=$1 w=$2 h=$3
  shift 3
  n=$# inputs='' chain='' labels='' i=0
  for f in "$@"; do
    inputs="$inputs -i $f"
    chain="$chain[$i]scale=$w:$h,pad=$((w + 8)):$h:0:0:red[p$i];"
    labels="$labels[p$i]"
    i=$((i + 1))
  done
  # shellcheck disable=SC2086
  ffmpeg -nostdin -v error -y $inputs -filter_complex "$chain${labels}hstack=inputs=$n,$credit" -frames:v 1 -q:v 3 "$to"
}
a=$out/end-block b=$out/wide
for kind in before:640:360 hand-flat:320:800 hand-grid:320:800; do
  k=${kind%%:*} size=${kind#*:}
  sheet "$out/1-end-block-$k-jun-jul-sep-nov.jpg" "${size%:*}" "${size#*:}" \
    "$a/june-$k.jpg" "$a/july-$k.jpg" "$a/september-$k.jpg" "$a/november-$k.jpg"
done
for k in hand-grid tied-grid tied-flat; do
  sheet "$out/2-wide-$k-jun-sep-nov.jpg" 800 500 "$b/june-$k.jpg" "$b/september-$k.jpg" "$b/november-$k.jpg"
done
sheet "$out/3-wide-tied-before-jun-sep-nov.jpg" 640 360 \
  "$b/june-tied-before.jpg" "$b/september-tied-before.jpg" "$b/november-tied-before.jpg"
sheet "$out/4-auto-same-flight-before.jpg" 640 360 \
  "$b/auto-same-june-before.jpg" "$b/auto-same-september-before.jpg" "$b/auto-same-november-before.jpg"
cp proof/PROOF.md "$out/PROOF.md"
