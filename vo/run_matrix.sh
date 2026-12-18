#!/usr/bin/env bash
# The VO matrix: ORB-SLAM3 mono on each (sequence, method, repeat), PARALLEL runs at a time, nice 19.
#
#   vo/run_matrix.sh MATRIX_DIR "01 04" "raw he clahe eeye" 5 4
#
# Raw frames come from $DATA/harbor_sequence_NN/raw_data/harbor_images_sequence_NN; a method's frames from
# $ENH/hNN-METHOD/images (uie-bench enhance, which must have finished: DONE). Each run goes to
# MATRIX_DIR/hNN-METHOD-rR/ (mono_folder writes DONE at its end); its console output to the same path + .log.
# A run that already has DONE is skipped, so the script can be restarted; a run folder without DONE is a failure
# to look at and is not overwritten. MATRIX_DIR/matrix.log has one line per start and finish (tail -f it).
set -euo pipefail

matrix=${1:?MATRIX_DIR}
seqs=${2:?sequences, e.g. "01 04"}
meths=${3:?methods, e.g. "raw he clahe eeye"}
reps=${4:?repeats}
par=${5:-4}

root=${ROOT:-$HOME/Projeler/oguz}
bench=${BENCH:-$root/uie_bench}
data=${DATA:-$root/data/aqualoc_harbour}
enh=${ENH:-$root/uie_bench_runs/enhanced}
orb=${ORB:-$root/orbslam3}
runner=$bench/vo/orbslam3/build/mono_folder
settings=$bench/vo/settings/aqualoc_harbour_mono.yaml
vocab=$orb/ORB_SLAM3/Vocabulary/ORBvoc.txt

# shellcheck source=/dev/null
source "$orb/env.sh"
for f in "$runner" "$settings" "$vocab"; do [[ -e $f ]] || { echo "missing $f" >&2; exit 1; }; done

mkdir -p "$matrix"
log=$matrix/matrix.log
jobs=()
for s in $seqs; do
  csv=$data/harbor_sequence_$s/raw_data/harbor_img_sequence_$s.csv
  [[ -f $csv ]] || { echo "missing $csv" >&2; exit 1; }
  for m in $meths; do
    if [[ $m == raw ]]; then
      imgs=$data/harbor_sequence_$s/raw_data/harbor_images_sequence_$s
    else
      [[ -f $enh/h$s-$m/DONE ]] || { echo "no finished enhancement $enh/h$s-$m" >&2; exit 1; }
      imgs=$enh/h$s-$m/images
    fi
    for ((r = 1; r <= reps; r++)); do jobs+=("$s $m $r $csv $imgs"); done
  done
done
{
  echo "$(date +%T) matrix: ${#jobs[@]} runs, $par at a time; seqs [$seqs] methods [$meths] repeats $reps"
  echo "$(date +%T) runner $runner; bench commit $(git -C "$bench" rev-parse HEAD 2>/dev/null || echo unknown)"
} | tee -a "$log"

one() {
  local s=$1 m=$2 r=$3 csv=$4 imgs=$5
  local out=$matrix/h$s-$m-r$r
  if [[ -f $out/DONE ]]; then echo "$(date +%T) skip $out (done)" >>"$log"; return 0; fi
  if [[ -e $out ]]; then echo "$(date +%T) FAIL $out exists without DONE; not overwritten" >>"$log"; return 1; fi
  echo "$(date +%T) start h$s-$m-r$r" >>"$log"
  local t0=$SECONDS
  local rc=0
  nice -n 19 "$runner" --vocab "$vocab" --settings "$settings" --csv "$csv" --images "$imgs" --out "$out" \
    >"$out.log" 2>&1 </dev/null || rc=$?
  if [[ $rc == 0 ]]; then
    echo "$(date +%T) done  h$s-$m-r$r in $((SECONDS - t0)) s" >>"$log"
  else
    # 134 is SIGABRT: ORB-SLAM3 aborts on some numerical failures (a NaN rotation in Sophus). A crash is a result
    # of the run, recorded as such; the folder is kept and not overwritten.
    echo "$(date +%T) FAIL  h$s-$m-r$r (status $rc), see $out.log" >>"$log"
    return 1
  fi
}
export -f one
export matrix log runner settings vocab

printf '%s\n' "${jobs[@]}" | xargs -P "$par" -L 1 bash -c 'one "$@"' _ && status=0 || status=$?
echo "$(date +%T) matrix finished, status $status" >>"$log"
[[ $status == 0 ]] && date -u +%FT%TZ >"$matrix/DONE"
exit "$status"
