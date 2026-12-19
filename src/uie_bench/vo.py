"""Visual odometry helpers: ORB-SLAM3 settings for AQUALOC, and trajectory scoring against its COLMAP ground truth.

The runner itself is C++ (vo/orbslam3/mono_folder.cc); these functions prepare its input and score its output.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import numpy as np

# ORB extractor settings. These are ORB-SLAM3's EuRoC monocular values; any change is a development choice, made on
# the dev sequences only and recorded here.
ORB_DEFAULTS = {"nFeatures": 1000, "scaleFactor": 1.2, "nLevels": 8, "iniThFAST": 20, "minThFAST": 7}


def _list_field(text: str, key: str) -> list[float]:
    m = re.search(rf"^\s*{key}\s*:\s*\[([^\]]*)\]", text, re.M | re.S)
    if not m:
        raise ValueError(f"no '{key}: [...]' in calibration")
    return [float(x) for x in m.group(1).replace("\n", " ").split(",") if x.strip()]


def _str_field(text: str, key: str) -> str:
    m = re.search(rf"^\s*{key}\s*:\s*(\S+)", text, re.M)
    if not m:
        raise ValueError(f"no '{key}:' in calibration")
    return m.group(1)


def read_kalibr_camera(path: str | Path) -> dict:
    """The cam0 block of a Kalibr-style camera YAML, as AQUALOC ships it."""
    text = Path(path).read_text()
    cam = {
        "camera_model": _str_field(text, "camera_model"),
        "distortion_model": _str_field(text, "distortion_model"),
        "intrinsics": _list_field(text, "intrinsics"),
        "distortion": _list_field(text, "distortion_coeffs"),
        "resolution": [int(v) for v in _list_field(text, "resolution")],
    }
    if cam["camera_model"] != "pinhole" or cam["distortion_model"] not in ("equidistant", "radtan"):
        raise ValueError(f"expected pinhole/equidistant (AQUALOC harbour) or pinhole/radtan (archaeological), got "
                         f"{cam['camera_model']}/{cam['distortion_model']}")
    if len(cam["intrinsics"]) != 4 or len(cam["distortion"]) != 4 or len(cam["resolution"]) != 2:
        raise ValueError("expected 4 intrinsics, 4 distortion coefficients and a 2-element resolution")
    return cam


def orbslam3_settings(cam: dict, fps: float, orb: dict | None = None, source: str = "") -> str:
    """ORB-SLAM3 (File.version 1.0) monocular settings. Kalibr's equidistant model is ORB-SLAM3's Kannala-Brandt
    (k1..k4); its radtan model is ORB-SLAM3's pinhole with k1, k2, p1, p2."""
    o = ORB_DEFAULTS | (orb or {})
    fx, fy, cx, cy = cam["intrinsics"]
    d = cam["distortion"]
    w, h = cam["resolution"]
    if cam["distortion_model"] == "equidistant":
        model = "KannalaBrandt8"
        dist = dict(zip(("k1", "k2", "k3", "k4"), d))
    else:
        model = "PinHole"
        dist = dict(zip(("k1", "k2", "p1", "p2"), d))
    dist_lines = "\n".join(f"Camera1.{k}: {v!r}" for k, v in dist.items())
    return f"""%YAML:1.0
# Written by uie_bench.vo from {source or 'a Kalibr camera file'}.
File.version: "1.0"
Camera.type: "{model}"
Camera1.fx: {fx!r}
Camera1.fy: {fy!r}
Camera1.cx: {cx!r}
Camera1.cy: {cy!r}
{dist_lines}
Camera.width: {w}
Camera.height: {h}
Camera.fps: {fps:g}
Camera.RGB: 0
ORBextractor.nFeatures: {o['nFeatures']}
ORBextractor.scaleFactor: {o['scaleFactor']}
ORBextractor.nLevels: {o['nLevels']}
ORBextractor.iniThFAST: {o['iniThFAST']}
ORBextractor.minThFAST: {o['minThFAST']}
Viewer.KeyFrameSize: 0.05
Viewer.KeyFrameLineWidth: 1.0
Viewer.GraphLineWidth: 0.9
Viewer.PointSize: 2.0
Viewer.CameraSize: 0.08
Viewer.CameraLineWidth: 3.0
Viewer.ViewpointX: 0.0
Viewer.ViewpointY: -0.7
Viewer.ViewpointZ: -1.8
Viewer.ViewpointF: 500.0
"""


def frame_timestamps(img_csv: str | Path) -> np.ndarray:
    """Frame timestamps (ns) in frame order, from an AQUALOC image CSV."""
    return np.loadtxt(img_csv, delimiter=",", usecols=0, comments="#", dtype=np.int64)


def load_ground_truth(gt_txt: str | Path, img_csv: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """AQUALOC COLMAP poses: (timestamps ns, positions Nx3). The files' first column is the frame index."""
    g = np.loadtxt(gt_txt)
    ts = frame_timestamps(img_csv)
    idx = g[:, 0].astype(np.int64)
    if not np.allclose(g[:, 0], idx) or idx.min() < 0 or idx.max() >= len(ts):
        raise ValueError(f"{gt_txt}: first column is not a frame index within {img_csv}")
    return ts[idx], g[:, 1:4]


def load_estimate(traj_txt: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """ORB-SLAM3 EuRoC-format trajectory: (timestamps ns as float, positions Nx3). Empty arrays if none."""
    p = Path(traj_txt)
    if not p.exists() or p.stat().st_size == 0:
        return np.empty(0), np.empty((0, 3))
    e = np.atleast_2d(np.loadtxt(p))
    return e[:, 0], e[:, 1:4]


def associate(t_gt: np.ndarray, t_est: np.ndarray, tol_ns: float = 1e6) -> tuple[np.ndarray, np.ndarray]:
    """Index pairs (gt, est) whose timestamps agree within tol_ns, nearest first. ORB-SLAM3 prints timestamps as
    doubles, so they are off by up to a few hundred ns; frames are 50 ms apart."""
    if len(t_est) == 0:
        return np.empty(0, int), np.empty(0, int)
    order = np.argsort(t_est)
    ts = t_est[order]
    pos = np.searchsorted(ts, t_gt)
    lo, hi = np.clip(pos - 1, 0, len(ts) - 1), np.clip(pos, 0, len(ts) - 1)
    pick = np.where(np.abs(t_gt - ts[lo]) <= np.abs(t_gt - ts[hi]), lo, hi)
    ok = np.abs(t_gt - ts[pick]) <= tol_ns
    return np.nonzero(ok)[0], order[pick[ok]]


def umeyama(src: np.ndarray, dst: np.ndarray, with_scale: bool = True) -> tuple[float, np.ndarray, np.ndarray]:
    """Least-squares similarity (s, R, t) with dst ≈ s R src + t (Umeyama 1991)."""
    if src.shape != dst.shape or src.shape[0] < 3:
        raise ValueError("need matching Nx3 point sets with N >= 3")
    mu_s, mu_d = src.mean(0), dst.mean(0)
    xs, xd = src - mu_s, dst - mu_d
    cov = xd.T @ xs / len(src)
    u, d, vt = np.linalg.svd(cov)
    sgn = np.eye(3)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        sgn[2, 2] = -1
    r = u @ sgn @ vt
    var_s = (xs ** 2).sum() / len(src)
    s = float(np.trace(np.diag(d) @ sgn) / var_s) if with_scale else 1.0
    t = mu_d - s * r @ mu_s
    return s, r, t


def tracking_states(frames_csv: str | Path) -> dict:
    """Frame counts per ORB-SLAM3 tracking state, from mono_folder's frames.csv."""
    names = {-1: "system_not_ready", 0: "no_images_yet", 1: "not_initialized", 2: "ok", 3: "recently_lost",
             4: "lost", 5: "ok_klt"}
    counts = {v: 0 for v in names.values()}
    n = 0
    with open(frames_csv) as f:
        for row in csv.DictReader(f):
            key = names.get(int(row["state"]), "other")
            counts[key] = counts.get(key, 0) + 1
            n += 1
    return {"frames": n, "states": counts}


def tracking_episodes(frames_csv: str | Path) -> dict:
    """Losses and restarts, from the state sequence in frames.csv.

    lost_episodes: entries into RECENTLY_LOST or LOST from a tracking state (OK, OK_KLT).
    new_maps: entries into NO_IMAGES_YET after the first frame; ORB-SLAM3's Atlas starts a new map that way once a
    loss lasts too long. maps = 1 + new_maps (maps can later be merged; see the console log).
    """
    tracking, lost = {2, 5}, {3, 4}
    prev = None
    lost_n = new_maps = 0
    with open(frames_csv) as f:
        for i, row in enumerate(csv.DictReader(f)):
            s = int(row["state"])
            if s in lost and prev in tracking:
                lost_n += 1
            if s == 0 and i > 0 and prev != 0:
                new_maps += 1
            prev = s
    return {"lost_episodes": lost_n, "new_maps": new_maps, "maps": 1 + new_maps}


def console_events(log: str | Path) -> dict:
    """Map merges and loop closures ORB-SLAM3 printed to the console (mono_folder's stdout, the run's .log)."""
    text = Path(log).read_text(errors="replace")
    return {"merges": len(re.findall(r"^Merge finished", text, re.M)),
            "merges_detected": len(re.findall(r"^\*Merge detected", text, re.M)),
            "loops_detected": len(re.findall(r"^\*Loop detected", text, re.M))}


def path_ratios(t_gt: np.ndarray, p_gt: np.ndarray, p_est_aligned: np.ndarray, window_ns: float = 15e9,
                max_step_ns: float | None = None, min_gt_path_m: float = 0.5) -> list[dict]:
    """Estimated against true path length in consecutive windows of the matched poses (aligned estimate).

    A tracker that reports OK while its pose stops following the camera (a scale collapse) keeps ATE coverage
    and tracking rate high; its path in the windows after the failure is a small fraction of the truth. Steps
    across a gap in the ground truth (longer than max_step_ns; default 2.4 times the median spacing of the ground
    truth, which is 0.6 s for the harbour's pose every 5 frames and 2.4 s for the archaeological sites' every 20) are
    not counted; windows where the camera moved less than min_gt_path_m are skipped, as the ratio of two short paths
    is mostly noise.
    """
    order = np.argsort(t_gt)
    t, g, e = t_gt[order], p_gt[order], p_est_aligned[order]
    out = []
    if len(t) < 2:
        return out
    if max_step_ns is None:
        max_step_ns = 2.4 * float(np.median(np.diff(t)))
    step_ok = np.diff(t) <= max_step_ns
    dg = np.linalg.norm(np.diff(g, axis=0), axis=1)
    de = np.linalg.norm(np.diff(e, axis=0), axis=1)
    win = ((t[1:] - t[0]) // window_ns).astype(int)
    for w in np.unique(win):
        m = (win == w) & step_ok
        lg, le = float(dg[m].sum()), float(de[m].sum())
        if lg >= min_gt_path_m:
            out.append({"start_s": float(w * window_ns / 1e9), "gt_path_m": lg, "est_path_m": le,
                        "ratio": le / lg})
    return out


# Windows whose path ratio falls outside this range are counted as off: the pose was not following the camera.
PATH_RATIO_OK = (0.5, 2.0)


def score_run(run: str | Path, gt_txt: str | Path, img_csv: str | Path, log: str | Path | None = None) -> dict:
    """ATE RMSE after Sim(3) alignment, over the ground-truth poses the run's (largest-map) trajectory covers.

    ATE alone flatters a run that tracked only a short stretch, so coverage is always reported with it; tracking
    rate alone flatters a run that kept "tracking" with a wrong pose, so the path-length ratio per 15 s window is
    reported too. `log` is the run's console output (default: <run>.log next to the run folder, if present).
    """
    run = Path(run)
    t_gt, p_gt = load_ground_truth(gt_txt, img_csv)
    t_est, p_est = load_estimate(run / "trajectory.txt")
    gi, ei = associate(t_gt, t_est)
    res: dict = {
        "run": str(run),
        "gt_poses": int(len(t_gt)),
        "est_poses": int(len(t_est)),
        "matched": int(len(gi)),
        "coverage": float(len(gi) / len(t_gt)),
    }
    if (run / "frames.csv").exists():
        st = tracking_states(run / "frames.csv")
        res["frames"] = st["frames"]
        res["states"] = st["states"]
        res["ok_fraction"] = st["states"]["ok"] / st["frames"] if st["frames"] else float("nan")
        res |= tracking_episodes(run / "frames.csv")
    log = Path(log) if log is not None else run.parent / (run.name + ".log")
    res["console_log"] = str(log) if log.exists() else None
    res |= console_events(log) if log.exists() else {"merges": None, "merges_detected": None,
                                                      "loops_detected": None}
    if len(gi) >= 3:
        s, r, t = umeyama(p_est[ei], p_gt[gi])
        aligned = s * (r @ p_est[ei].T).T + t
        err = np.linalg.norm(p_gt[gi] - aligned, axis=1)
        covered = p_gt[np.sort(gi)]
        path = float(np.linalg.norm(np.diff(covered, axis=0), axis=1).sum())
        wins = path_ratios(t_gt[gi], p_gt[gi], aligned)
        ratios = [w["ratio"] for w in wins]
        lo, hi = PATH_RATIO_OK
        res |= {"ate_rmse_m": float(np.sqrt((err ** 2).mean())), "ate_median_m": float(np.median(err)),
                "sim3_scale": s, "covered_path_m": path,
                "ate_rmse_pct_of_path": float(100 * np.sqrt((err ** 2).mean()) / path) if path > 0 else None,
                "path_windows": len(wins),
                "path_windows_off": sum(not lo <= x <= hi for x in ratios),
                "path_ratio_min": min(ratios) if ratios else None,
                "path_ratio_max": max(ratios) if ratios else None,
                "path_ratio_windows": wins}
    else:
        res |= {"ate_rmse_m": None, "ate_median_m": None, "sim3_scale": None, "covered_path_m": 0.0,
                "ate_rmse_pct_of_path": None, "path_windows": 0, "path_windows_off": None,
                "path_ratio_min": None, "path_ratio_max": None, "path_ratio_windows": []}
    return res


def write_score(run: str | Path, gt_txt: str | Path, img_csv: str | Path, log: str | Path | None = None) -> dict:
    res = score_run(run, gt_txt, img_csv, log)
    (Path(run) / "score.json").write_text(json.dumps(res, indent=1) + "\n")
    return res
