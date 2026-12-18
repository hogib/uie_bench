import json

import numpy as np
import pytest

from uie_bench import cli, vo


def _rot(axis, ang):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(ang) * k + (1 - np.cos(ang)) * k @ k


def test_umeyama_recovers_a_similarity():
    rng = np.random.default_rng(0)
    src = rng.normal(size=(50, 3))
    r, s, t = _rot([1, 2, 3], 0.7), 3.5, np.array([1.0, -2.0, 0.5])
    dst = s * src @ r.T + t
    s2, r2, t2 = vo.umeyama(src, dst)
    assert s2 == pytest.approx(s)
    assert np.allclose(r2, r) and np.allclose(t2, t)
    assert np.linalg.det(r2) == pytest.approx(1.0)


def test_umeyama_never_returns_a_reflection():
    rng = np.random.default_rng(1)
    src = rng.normal(size=(20, 3))
    dst = src * np.array([1, 1, -1])  # a mirror image: the best rotation is not the reflection
    _, r, _ = vo.umeyama(src, dst)
    assert np.linalg.det(r) == pytest.approx(1.0)


def test_associate_tolerates_double_rounding_and_skips_gaps():
    t_gt = np.array([0, 50_000_000, 100_000_000, 150_000_000], dtype=np.int64) + 1_523_957_607_455_213_652
    t_est = np.array([t_gt[0] + 300.0, t_gt[2] - 200.0, t_gt[3] + 5e6])  # the last is 5 ms off: no match
    gi, ei = vo.associate(t_gt, t_est)
    assert gi.tolist() == [0, 2] and ei.tolist() == [0, 1]
    assert vo.associate(t_gt, np.empty(0))[0].size == 0


def _write_seq(tmp_path, n=40):
    ts = 1_523_957_607_455_213_652 + 50_000_000 * np.arange(n, dtype=np.int64)
    csv_p = tmp_path / "img.csv"
    csv_p.write_text("#timestamp [ns], frame_id\n" + "".join(f"{t},frame{i:06d}.png\n" for i, t in enumerate(ts)))
    idx = np.arange(0, n, 5)
    pos = np.c_[np.cos(idx / 10.0), np.sin(idx / 10.0), 0.1 * idx]
    gt = tmp_path / "gt.txt"
    np.savetxt(gt, np.c_[idx.astype(float), pos, np.tile([0, 0, 0, 1.0], (len(idx), 1))])
    return ts, idx, pos, csv_p, gt


def test_score_run_is_zero_for_a_scaled_rotated_copy_and_reports_coverage(tmp_path):
    ts, idx, pos, csv_p, gt = _write_seq(tmp_path)
    run = tmp_path / "run"
    run.mkdir()
    keep = idx[2:]  # tracking started late: the first two ground-truth poses are not covered
    est = 0.2 * pos[2:] @ _rot([0, 0, 1], 1.0).T + 4.0
    np.savetxt(run / "trajectory.txt",
               np.c_[ts[keep].astype(float), est, np.tile([0, 0, 0, 1.0], (len(keep), 1))], fmt="%.6f")
    (run / "frames.csv").write_text("index,timestamp_ns,state,track_ms\n"
                                    + "".join(f"{i},{t},{1 if i < 10 else 2},5.0\n" for i, t in enumerate(ts)))
    res = vo.score_run(run, gt, csv_p)
    assert res["matched"] == len(keep) and res["coverage"] == pytest.approx(len(keep) / len(idx))
    assert res["ate_rmse_m"] == pytest.approx(0, abs=1e-5)  # positions were written to 6 decimals, then x5
    assert res["sim3_scale"] == pytest.approx(5.0)
    assert res["states"]["not_initialized"] == 10 and res["ok_fraction"] == pytest.approx(30 / 40)


def test_score_run_without_a_trajectory_has_no_ate(tmp_path):
    _, _, _, csv_p, gt = _write_seq(tmp_path)
    run = tmp_path / "run"
    run.mkdir()
    res = vo.score_run(run, gt, csv_p)
    assert res["matched"] == 0 and res["coverage"] == 0 and res["ate_rmse_m"] is None


def test_settings_from_an_aqualoc_style_calibration(tmp_path):
    calib = tmp_path / "cam.yaml"
    calib.write_text("""cam0:
  cam_overlaps: []
  camera_model: pinhole
  distortion_coeffs: [-0.06, -0.003, 0.027,
    -0.030]
  distortion_model: equidistant
  intrinsics: [413.3, 413.7, 305.9, 259.4]
  resolution: [640, 512]
  rostopic: /camera/image_raw
""")
    out = tmp_path / "s.yaml"
    assert cli.main(["vo-settings", "--calib", str(calib), "--fps", "20", "--out", str(out)]) == 0
    text = out.read_text()
    assert 'Camera.type: "KannalaBrandt8"' in text and "Camera1.k4: -0.03" in text and "Camera.width: 640" in text
    assert cli.main(["vo-settings", "--calib", str(calib), "--fps", "20", "--out", str(out)]) == 2  # no overwrite


def test_vo_score_refuses_an_unfinished_run(tmp_path):
    _, _, _, csv_p, gt = _write_seq(tmp_path)
    (tmp_path / "run").mkdir()
    assert cli.main(["vo-score", "--run", str(tmp_path / "run"), "--gt", str(gt), "--csv", str(csv_p)]) == 1
    (tmp_path / "run" / "DONE").write_text("ok\n")
    assert cli.main(["vo-score", "--run", str(tmp_path / "run"), "--gt", str(gt), "--csv", str(csv_p)]) == 0
    assert json.loads((tmp_path / "run" / "score.json").read_text())["matched"] == 0
