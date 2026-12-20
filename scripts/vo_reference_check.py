"""Is each sequence's reference trajectory clean enough for the path-ratio test?

Uses only the reference, never a run, so its verdict cannot depend on a method. It was written after the
archaeological test of 2026-12-19, when every run of every method on sequences 04 and 09 was flagged as a silent
failure (see docs/FREEZE.md, Changes after the freeze). For each sequence it prints:

- spikes: single reference poses that jump away and come back (both steps longer than 4 times the median step and
  than 0.3 m, with the poses either side less than half that step apart). A spike adds twice its length to the
  reference path of one 15-s window and so pushes every run's path ratio there down.
- jitter: reference path length over the path of a 5-pose moving average, for the whole sequence and its worst
  15-s window (steps across a gap longer than 2.4 s are left out, as in `uie_bench.vo.path_ratios`).

A sequence fails if it has a spike or its whole-sequence jitter is above 1.4.

Usage:
  uv run python scripts/vo_reference_check.py --site archaeo --data ~/data/Archaeological_site_sequences \
    --seqs "01 02 03 04 05 07 08 09 10"
"""
import argparse
from pathlib import Path

import numpy as np

from uie_bench import vo
from uie_bench.vo_table import site_paths

SPIKE_X_MEDIAN, SPIKE_MIN_M, SMOOTH_POSES, MAX_STEP_S, WINDOW_S, JITTER_MAX = 4.0, 0.3, 5, 2.4, 15.0, 1.4


def check(t: np.ndarray, p: np.ndarray) -> dict:
    o = np.argsort(t)
    t, p = t[o], p[o]
    step = np.linalg.norm(np.diff(p, axis=0), axis=1)
    med = float(np.median(step))
    spikes = []
    for i in range(1, len(p) - 1):
        s = min(step[i - 1], step[i])
        if s > SPIKE_X_MEDIAN * med and s > SPIKE_MIN_M and np.linalg.norm(p[i + 1] - p[i - 1]) < 0.5 * s:
            spikes.append((float((t[i] - t[0]) / 1e9), float(s)))
    k = SMOOTH_POSES
    sm = np.stack([np.convolve(p[:, j], np.ones(k) / k, mode="same") for j in range(3)], axis=1)
    sm_step = np.linalg.norm(np.diff(sm, axis=0), axis=1)
    use = np.diff(t) / 1e9 <= MAX_STEP_S
    use[:k] = use[-k:] = False  # the moving average is cut short at both ends
    win = ((t[1:] - t[0]) // (WINDOW_S * 1e9)).astype(int)
    per_win = [step[m].sum() / sm_step[m].sum() for w in np.unique(win)
               if sm_step[m := (win == w) & use].sum() > 0.5]
    jitter = float(step[use].sum() / sm_step[use].sum())
    return {"poses": len(t), "median_step_m": med, "spikes": spikes, "jitter": jitter,
            "jitter_worst_window": float(max(per_win)), "windows": len(per_win),
            "fails": bool(spikes) or jitter > JITTER_MAX}


def main():
    ap = argparse.ArgumentParser(description="Spike and jitter check of reference trajectories.")
    ap.add_argument("--site", required=True, choices=["harbour", "archaeo"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--seqs", required=True, help='e.g. "01 02 03"')
    a = ap.parse_args()
    print("seq  poses  median step m  jitter  worst window  spikes (s from first pose, m)  verdict")
    for s in a.seqs.split():
        gt, img = site_paths(a.site, Path(a.data).expanduser(), s)
        r = check(*vo.load_ground_truth(gt, img))
        spikes = ", ".join(f"{ts:.0f} s {m:.2f}" for ts, m in r["spikes"]) or "none"
        print(f"{s:>3}  {r['poses']:5d}  {r['median_step_m']:13.3f}  {r['jitter']:6.2f}  "
              f"{r['jitter_worst_window']:12.2f}  {spikes:30}  {'FAIL' if r['fails'] else 'ok'}")


if __name__ == "__main__":
    main()
