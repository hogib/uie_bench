#!/usr/bin/env bash
# The VO matrix: ORB-SLAM3 mono on each (sequence, method, repeat), PARALLEL runs at a time, nice 19.
#
#   vo/run_matrix.sh MATRIX_DIR "01 04" "raw he clahe eeye" 5 4
#   SITE=archaeo vo/run_matrix.sh MATRIX_DIR "06" "raw he clahe eeye" 10 4
#
# SITE=harbour (default): raw frames from $DATA/harbor_sequence_NN/raw_data/harbor_images_sequence_NN, settings
# aqualoc_harbour_mono.yaml, run names hNN-... SITE=archaeo: raw frames from
# $DATA/archaeo_sequence_NN/raw_data/images_sequence_N (N without the leading zero, as AQUALOC names them),
# settings aqualoc_archaeo_mono.yaml, run names aNN-... A method's frames come from $ENH/<prefix>NN-METHOD/images
# (uie-bench enhance, which must have finished: DONE). Each run goes to MATRIX_DIR/<prefix>NN-METHOD-rR/
# (mono_folder writes DONE at its end); its console output to the same path + .log.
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
site=${SITE:-harbour}
case $site in
  harbour) data=${DATA:-$root/data/aqualoc_harbour}; pre=h ;;
  archaeo) data=${DATA:-$root/data/aqualoc_archaeo}; pre=a ;;
  *) echo "SITE must be harbour or archaeo, not $site" >&2; exit 1 ;;
esac
enh=${ENH:-$root/uie_bench_runs/enhanced}
orb=${ORB:-$root/orbslam3}
runner=$bench/vo/orbslam3/build/mono_folder
settings=$bench/vo/settings/aqualoc_${site}_mono.yaml
vocab=$orb/ORB_SLAM3/Vocabulary/ORBvoc.txt

# shellcheck source=/dev/null
source "$orb/env.sh"
for f in "$runner" "$settings" "$vocab"; do [[ -e $f ]] || { echo "missing $f" >&2; exit 1; }; done

mkdir -p "$matrix"
log=$matrix/matrix.log
jobs=()
for s in $seqs; do
  if [[ $site == harbour ]]; then
    csv=$data/harbor_sequence_$s/raw_data/harbor_img_sequence_$s.csv
    rawimgs=$data/harbor_sequence_$s/raw_data/harbor_images_sequence_$s
  else
    csv=$data/archaeo_sequence_$s/raw_data/img_sequence_$((10#$s)).csv
    rawimgs=$data/archaeo_sequence_$s/raw_data/images_sequence_$((10#$s))
  fi
  [[ -f $csv ]] || { echo "missing $csv" >&2; exit 1; }
  for m in $meths; do
    if [[ $m == raw ]]; then
      imgs=$rawimgs
    else
      [[ -f $enh/$pre$s-$m/DONE ]] || { echo "no finished enhancement $enh/$pre$s-$m" >&2; exit 1; }
      imgs=$enh/$pre$s-$m/images
    fi
    for ((r = 1; r <= reps; r++)); do jobs+=("$s $m $r $csv $imgs"); done
  done
done
{
  echo "$(date +%T) matrix: ${#jobs[@]} runs, $par at a time; site $site, seqs [$seqs] methods [$meths] repeats $reps"
  echo "$(date +%T) runner $runner; bench commit $(git -C "$bench" rev-parse HEAD 2>/dev/null || echo unknown)"
} | tee -a "$log"

one() {
  local s=$1 m=$2 r=$3 csv=$4 imgs=$5
  local out=$matrix/$pre$s-$m-r$r
  if [[ -f $out/DONE ]]; then echo "$(date +%T) skip $out (done)" >>"$log"; return 0; fi
  if [[ -e $out ]]; then echo "$(date +%T) FAIL $out exists without DONE; not overwritten" >>"$log"; return 1; fi
  echo "$(date +%T) start $pre$s-$m-r$r" >>"$log"
  local t0=$SECONDS
  local rc=0
  nice -n 19 "$runner" --vocab "$vocab" --settings "$settings" --csv "$csv" --images "$imgs" --out "$out" \
    >"$out.log" 2>&1 </dev/null || rc=$?
  if [[ $rc == 0 ]]; then
    echo "$(date +%T) done  $pre$s-$m-r$r in $((SECONDS - t0)) s" >>"$log"
  else
    # 134 is SIGABRT: ORB-SLAM3 aborts on some numerical failures (a NaN rotation in Sophus). A crash is a result
    # of the run, recorded as such; the folder is kept and not overwritten.
    echo "$(date +%T) FAIL  $pre$s-$m-r$r (status $rc), see $out.log" >>"$log"
    return 1
  fi
}
export -f one
export matrix log runner settings vocab pre

printf '%s\n' "${jobs[@]}" | xargs -P "$par" -L 1 bash -c 'one "$@"' _ && status=0 || status=$?
echo "$(date +%T) matrix finished, status $status" >>"$log"
[[ $status == 0 ]] && date -u +%FT%TZ >"$matrix/DONE"
exit "$status"
