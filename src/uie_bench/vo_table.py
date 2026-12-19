"""uie-bench vo-table: the frozen VO report (docs/FREEZE.md section 3) from a run_matrix.sh output folder.

    uv run uie-bench vo-table --matrix runs/M --site harbour --data ~/data/Harbor_sites_sequences \
        --seqs "02 03 05 06 07" --methods "raw he clahe eeye" --reps 10 [--score] --out runs/M-table

Every run the protocol expects is accounted for: scored, crashed (its folder has no DONE: ORB-SLAM3 aborted, which
the protocol counts as a failed run, not rerun), unscored (finished but no score.json, which is an error unless
--score scores it), or missing (never started, also an error). Per site, sequence and method it reports the count
of finished runs, crashes, silent failures (any path window off) and runs that lost track; coverage median and range
over finished runs; ATE median and range over finished runs that are not silent failures, with their count. The
numbers come only from score.json (vo-score); nothing is rescored here unless --score is given, and then only runs
that have no score yet. Tables are generated, never typed.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

SITES = {
    # prefix of run names, reference trajectory and image CSV under the site's data folder (AQUALOC layout)
    "harbour": ("h", "harbor_groundtruth_files/new_harbor_colmap_traj_sequence_{s}.txt",
                "harbor_sequence_{s}/raw_data/harbor_img_sequence_{s}.csv"),
    "archaeo": ("a", "archaeo_groundtruth_files/new_archaeo_colmap_traj_sequence_{s}.txt",
                "archaeo_sequence_{s}/raw_data/img_sequence_{n}.csv"),
}
METHOD_NAMES = {"raw": "Raw", "he": "HE", "clahe": "CLAHE", "eeye": "Electric-eye correction"}


def site_paths(site: str, data: Path, s: str) -> tuple[Path, Path]:
    _, gt, img = SITES[site]
    return data / gt.format(s=s), data / img.format(s=s, n=int(s, 10))


def run_status(run: Path) -> str:
    if not run.exists():
        return "missing"
    if not (run / "DONE").exists():
        return "crash"
    return "scored" if (run / "score.json").exists() else "unscored"


def collect(matrix: Path, site: str, seqs: list[str], methods: list[str], reps: int) -> list[dict]:
    pre = SITES[site][0]
    rows = []
    for s in seqs:
        for m in methods:
            for r in range(1, reps + 1):
                name = f"{pre}{s}-{m}-r{r}"
                run = matrix / name
                row: dict = {"run": name, "seq": s, "method": m, "rep": r, "status": run_status(run)}
                if row["status"] == "scored":
                    sc = json.loads((run / "score.json").read_text())
                    row |= {k: sc.get(k) for k in ("coverage", "ate_rmse_m", "lost_episodes", "maps", "merges",
                                                   "loops_detected", "path_windows", "path_windows_off")}
                    row["silent"] = (sc.get("path_windows_off") or 0) > 0
                    row["lost"] = (sc.get("lost_episodes") or 0) > 0
                rows.append(row)
    return rows


def _mmm(xs: list[float]) -> tuple[float, float, float] | None:
    return (statistics.median(xs), min(xs), max(xs)) if xs else None


def summarise(rows: list[dict], seqs: list[str], methods: list[str]) -> list[dict]:
    out = []
    for s in seqs:
        for m in methods:
            rs = [r for r in rows if r["seq"] == s and r["method"] == m]
            done = [r for r in rs if r["status"] == "scored"]
            ok = [r for r in done if not r["silent"]]
            out.append({
                "seq": s, "method": m, "runs": len(rs), "finished": len(done),
                "crashes": sum(r["status"] == "crash" for r in rs),
                "silent": sum(r["silent"] for r in done), "lost": sum(r["lost"] for r in done),
                "loops": sum((r["loops_detected"] or 0) > 0 for r in done),
                "merges": sum((r["merges"] or 0) > 0 for r in done),
                "coverage": _mmm([r["coverage"] for r in done]),
                "ate_n": len(ok), "ate": _mmm([r["ate_rmse_m"] for r in ok]),
            })
    return out


def _fmt(t: tuple[float, float, float] | None, d: int, dash: str) -> str:
    return "--" if t is None else f"{t[0]:.{d}f} [{t[1]:.{d}f}{dash}{t[2]:.{d}f}]"


def markdown(summary: list[dict], site: str) -> str:
    lines = [f"| {site} seq | Method | Finished / crashed | Silent failures | Lost track | Coverage, median [range] "
             "| ATE (m), median [range] (runs) |", "|---|---|---|---|---|---|---|"]
    for r in summary:
        lines.append(f"| {r['seq']} | {METHOD_NAMES.get(r['method'], r['method'])} | {r['finished']} / "
                     f"{r['crashes']} | {r['silent']} | {r['lost']} | {_fmt(r['coverage'], 2, '–')} | "
                     f"{_fmt(r['ate'], 2, '–')} ({r['ate_n']}) |")
    return "\n".join(lines) + "\n"


def latex_rows(summary: list[dict]) -> str:
    lines = []
    for r in summary:
        lines.append(f"{r['seq']} & {METHOD_NAMES.get(r['method'], r['method'])} & {r['finished']}/{r['crashes']} & "
                     f"{r['silent']} & {_fmt(r['coverage'], 2, '--')} & {_fmt(r['ate'], 2, '--')} \\\\")
    return "\n".join(lines) + "\n"


def write(out: Path, rows: list[dict], summary: list[dict], site: str, record: dict) -> None:
    out.mkdir(parents=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(out / "runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    with open(out / "summary.csv", "w", newline="") as f:
        flat = []
        for r in summary:
            d = {k: v for k, v in r.items() if k not in ("coverage", "ate")}
            for k in ("coverage", "ate"):
                t = r[k] or (None, None, None)
                d |= {f"{k}_median": t[0], f"{k}_min": t[1], f"{k}_max": t[2]}
            flat.append(d)
        w = csv.DictWriter(f, fieldnames=list(flat[0]))
        w.writeheader()
        w.writerows(flat)
    (out / "table.md").write_text(markdown(summary, site))
    (out / "table_rows.tex").write_text(latex_rows(summary))
    (out / "vo_table.json").write_text(json.dumps(record, indent=1) + "\n")


def problems(rows: list[dict]) -> list[str]:
    return [f"{r['run']}: {r['status']}" for r in rows if r["status"] in ("missing", "unscored")]


def report(rows: list[dict]) -> str:
    n = {k: sum(r["status"] == k for r in rows) for k in ("scored", "crash", "unscored", "missing")}
    return ", ".join(f"{v} {k}" for k, v in n.items())


def main_score_missing(matrix: Path, site: str, data: Path, rows: list[dict], log=print) -> int:
    """Score finished runs that have no score.json yet (vo-score), so a table never mixes scored and unscored."""
    from . import vo

    n = 0
    for r in rows:
        if r["status"] != "unscored":
            continue
        gt, img = site_paths(site, data, r["seq"])
        for p in (gt, img):
            if not p.exists():
                print(f"uie-bench: missing {p}", file=sys.stderr)
                return -1
        vo.write_score(matrix / r["run"], gt, img, None)
        n += 1
        log(f"scored {r['run']}")
    return n
