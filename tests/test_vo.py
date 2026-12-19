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


def _frames_csv(path, states):
    path.write_text("index,timestamp_ns,state,track_ms\n" + "".join(f"{i},{i},{s},5.0\n" for i, s in enumerate(states)))


def test_tracking_episodes_count_losses_and_new_maps(tmp_path):
    # init, track, lost (new map), re-init, track, a short loss that recovers, track
    _frames_csv(tmp_path / "frames.csv", [1, 1, 2, 2, 3, 3, 0, 1, 1, 2, 2, 3, 2, 2])
    assert vo.tracking_episodes(tmp_path / "frames.csv") == {"lost_episodes": 2, "new_maps": 1, "maps": 2}


def test_console_events_count_merges_and_loops(tmp_path):
    log = tmp_path / "run.log"
    log.write_text("Creation of new map with id: 1\n*Merge detected\nstuff\nMerge finished!\n*Loop detected\n")
    assert vo.console_events(log) == {"merges": 1, "merges_detected": 1, "loops_detected": 1}


def test_path_ratios_flag_a_pose_that_stops_following_the_camera():
    t = (np.arange(240) * 0.25e9).astype(np.int64)  # 60 s of poses every 0.25 s
    g = np.c_[0.1 * np.arange(240), np.zeros(240), np.zeros(240)]  # 0.4 m/s in a straight line
    good = vo.path_ratios(t, g, g.copy())
    assert len(good) == 4 and all(w["ratio"] == pytest.approx(1.0) for w in good)
    frozen = g.copy()
    frozen[120:] = frozen[119] + 1e-4 * np.arange(120)[:, None]  # "tracking" on, but the pose barely moves
    r = [w["ratio"] for w in vo.path_ratios(t, g, frozen)]
    assert r[0] == pytest.approx(1.0) and r[1] == pytest.approx(1.0) and max(r[2:]) < 0.01
    gap = vo.path_ratios(np.r_[t[:100], t[140:]], np.r_[g[:100], g[140:]], np.r_[g[:100], g[140:]])
    assert all(w["ratio"] == pytest.approx(1.0) for w in gap)  # the step across a ground-truth gap is not counted


def test_score_run_reads_the_console_log_next_to_the_run(tmp_path):
    ts, idx, pos, csv_p, gt = _write_seq(tmp_path)
    run = tmp_path / "run"
    run.mkdir()
    np.savetxt(run / "trajectory.txt", np.c_[ts[idx].astype(float), pos, np.tile([0, 0, 0, 1.0], (len(idx), 1))])
    _frames_csv(run / "frames.csv", [1] + [2] * 39)
    assert vo.score_run(run, gt, csv_p)["merges"] is None
    (tmp_path / "run.log").write_text("*Merge detected\nMerge finished!\n")
    res = vo.score_run(run, gt, csv_p)
    assert res["merges"] == 1 and res["maps"] == 1 and res["lost_episodes"] == 0


def test_settings_for_the_archaeological_radtan_camera(tmp_path):
    calib = tmp_path / "cam.yaml"
    calib.write_text("""cam0:
  cam_overlaps: []
  camera_model: pinhole
  distortion_coeffs: [-0.1255945656257394, 0.053221287232781606, 9.94070021080493e-05,
    9.550660927242349e-05]
  distortion_model: radtan
  intrinsics: [543.3327734182214, 542.398772982566, 489.02536042247897, 305.38727712002805]
  resolution: [968, 608]
  rostopic: /camera/image_raw
""")
    text = vo.orbslam3_settings(vo.read_kalibr_camera(calib), 20)
    assert 'Camera.type: "PinHole"' in text
    assert "Camera1.p1: 9.94070021080493e-05" in text and "Camera1.p2: 9.550660927242349e-05" in text
    assert "Camera1.k3" not in text and "Camera1.k4" not in text
    assert "Camera.width: 968" in text and "Camera.height: 608" in text


def test_other_distortion_models_are_refused(tmp_path):
    calib = tmp_path / "cam.yaml"
    calib.write_text("cam0:\n  camera_model: omni\n  distortion_model: radtan\n  intrinsics: [1, 1, 1, 1]\n"
                     "  distortion_coeffs: [0, 0, 0, 0]\n  resolution: [10, 10]\n")
    import pytest
    with pytest.raises(ValueError):
        vo.read_kalibr_camera(calib)


def test_path_ratios_follow_the_reference_spacing():
    # The archaeological reference has a pose every 20 frames (1 s at 20 fps): those steps are not gaps.
    t = (np.arange(60) * 1e9).astype(np.int64)
    g = np.c_[0.4 * np.arange(60), np.zeros(60), np.zeros(60)]
    wins = vo.path_ratios(t, g, g.copy())
    assert len(wins) == 4 and all(w["ratio"] == pytest.approx(1.0) for w in wins)
    gap = vo.path_ratios(np.r_[t[:20], t[30:]], np.r_[g[:20], g[30:]], np.r_[g[:20], g[30:]])
    assert sum(w["gt_path_m"] for w in gap) == pytest.approx(0.4 * 48)  # 19 + 29 steps; the 10 s jump is left out
