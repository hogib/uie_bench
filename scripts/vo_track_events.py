"""When does each run lose track, which stretch does its saved map cover, and where does its path go wrong?

Diagnostic, after scoring; changes no result. For every run of one sequence it prints, in seconds from the first
frame: the frames where tracking was lost (an entry into RECENTLY_LOST or LOST from a tracking state), where a new
map was started, the stretch of the reference the saved map covers, and the path-length ratio of each 15-s window
(as in `uie_bench.vo.path_ratios`, but placed on the sequence's own clock rather than the map's).

Usage (harbour sequence 07 of the 2026-12-19 test):
  uv run python scripts/vo_track_events.py --runs runs/2026-12-19-vo-test-harbour --prefix h07 \
    --gt ~/data/Harbor_sites_sequences/harbor_groundtruth_files/new_harbor_colmap_traj_sequence_07.txt \
    --img-csv ~/data/Harbor_sites_sequences/harbor_sequence_07/raw_data/harbor_img_sequence_07.csv
"""
import argparse
import csv
import json
from pathlib import Path

from uie_bench import vo

TRACKING, LOST = {2, 5}, {3, 4}


def main():
    ap = argparse.ArgumentParser(description="Tracking losses, map span and path-ratio windows per run.")
    ap.add_argument("--runs", required=True, help="run_matrix output folder")
    ap.add_argument("--prefix", required=True, help="run name prefix, e.g. h07")
    ap.add_argument("--gt", required=True)
    ap.add_argument("--img-csv", required=True)
    ap.add_argument("--methods", default="raw he clahe eeye")
    ap.add_argument("--reps", type=int, default=10)
    a = ap.parse_args()

    img_csv = Path(a.img_csv).expanduser()
    ts = vo.frame_timestamps(img_csv)
    t0 = ts[0]
    t_gt, p_gt = vo.load_ground_truth(Path(a.gt).expanduser(), img_csv)
    print(f"{len(ts)} frames over {(ts[-1] - t0) / 1e9:.1f} s; reference {(t_gt[0] - t0) / 1e9:.1f}"
          f"-{(t_gt[-1] - t0) / 1e9:.1f} s")
    sec = lambda t: float((t - t0) / 1e9)  # noqa: E731

    for m in a.methods.split():
        for r in range(1, a.reps + 1):
            run = Path(a.runs) / f"{a.prefix}-{m}-r{r}"
            with open(run / "frames.csv") as f:
                rows = list(csv.DictReader(f))
            st = [int(x["state"]) for x in rows]
            ft = [int(x["timestamp_ns"]) for x in rows]
            lost = [sec(ft[i]) for i in range(1, len(st)) if st[i] in LOST and st[i - 1] in TRACKING]
            new = [sec(ft[i]) for i in range(1, len(st)) if st[i] == 0 and st[i - 1] != 0]
            t_e, p_e = vo.load_estimate(run / "trajectory.txt")
            ig, ie = vo.associate(t_gt, t_e)
            s, rot, t = vo.umeyama(p_e[ie], p_gt[ig])
            al = (s * (rot @ p_e[ie].T)).T + t
            start = sec(t_gt[ig].min())
            windows = [(round(start + w["start_s"]), round(w["ratio"], 2))
                       for w in vo.path_ratios(t_gt[ig], p_gt[ig], al)]
            score = json.loads((run / "score.json").read_text())
            print(f"{run.name:16s} lost {[round(x, 1) for x in lost]} new map {[round(x, 1) for x in new]} "
                  f"map {start:.0f}-{sec(t_gt[ig].max()):.0f} s cover {score['coverage']:.2f} "
                  f"ATE {score['ate_rmse_m']:.3f} windows {windows}")


if __name__ == "__main__":
    main()
