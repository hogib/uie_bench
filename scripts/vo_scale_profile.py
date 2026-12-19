"""Where along a sequence does a monocular trajectory's scale change? Diagnostic, after scoring; changes no result.

For every run of one sequence, the estimate is associated with the reference as `uie_bench.vo.score_run` does. The
script then gives, per method (median over runs):
  - the RMS position error in each of K segments after one Sim(3) alignment of the whole run (as the ATE);
  - the RMS error in each segment after aligning that segment alone (local shape, without drift);
  - each segment's own Sim(3) scale relative to the scale of the run's second half;
and per run, the whole-run ATE against the scale of the first quarter relative to the rest, with their correlation.

Usage (harbour sequence 05 of the 2026-12-19 test):
  uv run python scripts/vo_scale_profile.py --runs runs/2026-12-19-vo-test-harbour --prefix h05 \
    --gt ~/data/Harbor_sites_sequences/harbor_groundtruth_files/new_harbor_colmap_traj_sequence_05.txt \
    --img-csv ~/data/Harbor_sites_sequences/harbor_sequence_05/raw_data/harbor_img_sequence_05.csv
"""
import argparse
from pathlib import Path

import numpy as np

from uie_bench import vo


def sim3(p_est, p_ref):
    s, r, t = vo.umeyama(p_est, p_ref)
    return s, (s * (r @ p_est.T)).T + t


def rms(a, b):
    return float(np.sqrt((np.linalg.norm(a - b, axis=1) ** 2).mean()))


def main():
    ap = argparse.ArgumentParser(description="Where along a sequence does a monocular trajectory's scale change?")
    ap.add_argument("--runs", required=True, help="run_matrix output folder")
    ap.add_argument("--prefix", required=True, help="run name prefix, e.g. h05")
    ap.add_argument("--gt", required=True)
    ap.add_argument("--img-csv", required=True)
    ap.add_argument("--methods", default="raw he clahe eeye")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--segments", type=int, default=8)
    a = ap.parse_args()

    t_gt, p_gt = vo.load_ground_truth(Path(a.gt).expanduser(), Path(a.img_csv).expanduser())
    n, k = len(t_gt), a.segments
    seg = np.linspace(0, n, k + 1).astype(int)
    starts = " ".join(f"{(t_gt[seg[i]] - t_gt[0]) / 1e9:6.0f}" for i in range(k))
    print(f"reference: {n} poses over {(t_gt[-1] - t_gt[0]) / 1e9:.0f} s; start-to-end distance "
          f"{np.linalg.norm(p_gt[0] - p_gt[-1]):.2f} m")
    print(f"segment start (s)        {starts}")

    per_run = []
    tables = {"RMS error per segment, whole-run alignment (m)": {},
              "RMS error per segment, segment aligned alone (m)": {},
              "segment scale / scale of the second half": {}}
    for m in a.methods.split():
        rows = [[], [], []]
        for r in range(1, a.reps + 1):
            run = Path(a.runs) / f"{a.prefix}-{m}-r{r}"
            t_e, p_e = vo.load_estimate(run / "trajectory.txt")
            ig, ie = vo.associate(t_gt, t_e)
            pe, pg = p_e[ie], p_gt[ig]
            _, al = sim3(pe, pg)
            half = ig >= n // 2
            s_half, _ = sim3(pe[half], pg[half])
            g, loc, sc = [], [], []
            for i in range(k):
                sel = (ig >= seg[i]) & (ig < seg[i + 1])
                if sel.sum() < 10:
                    g.append(np.nan); loc.append(np.nan); sc.append(np.nan)
                    continue
                g.append(rms(al[sel], pg[sel]))
                s_i, al_i = sim3(pe[sel], pg[sel])
                loc.append(rms(al_i, pg[sel]))
                sc.append(s_i / s_half)
            rows[0].append(g); rows[1].append(loc); rows[2].append(sc)
            q = ig < n // 4
            s_q, _ = sim3(pe[q], pg[q])
            s_rest, _ = sim3(pe[~q], pg[~q])
            per_run.append((run.name, rms(al, pg), s_q / s_rest))
        for (name, tab), v in zip(tables.items(), rows):
            tab[m] = np.nanmedian(np.array(v, dtype=float), axis=0)

    for name, tab in tables.items():
        print(f"\n{name}, median over runs")
        for m, v in tab.items():
            print(f"{m:24s} " + " ".join(f"{x:6.3f}" for x in v))

    print("\nrun, ATE (m), scale of the first quarter / scale of the rest")
    for name, ate, ratio in per_run:
        print(f"{name:20s} {ate:.3f} {ratio:.3f}")
    x = np.array([[ate, ratio] for _, ate, ratio in per_run])
    print(f"\nPearson r(ATE, scale ratio) over {len(x)} runs = {np.corrcoef(x[:, 0], x[:, 1])[0, 1]:.3f}")


if __name__ == "__main__":
    main()
