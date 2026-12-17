import json
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from uie_bench import cli, eeye
from uie_bench.timing import run_timed

NATIVE = Path(__file__).resolve().parents[1] / "native"


def test_run_timed_counts_and_cycles(frames):
    calls = []
    run = run_timed(lambda f: calls.append(f), frames, warmup=3, iterations=10, log=lambda _: None)
    assert len(calls) == 13 and len(run.ms) == 10
    assert list(run.frame) == [i % len(frames) for i in range(10)]
    s = run.summary()
    assert s["iterations"] == 10 and s["ms_p50"] <= s["ms_p99"] <= s["ms_max"]


def test_run_timed_hooks_bracket_the_timed_loop(frames):
    events = []
    run_timed(lambda f: events.append("call"), frames, warmup=2, iterations=3, log=lambda _: None,
              on_start=lambda: events.append("start"), on_end=lambda: events.append("end"))
    assert events == ["call", "call", "start", "call", "call", "call", "end"]


def test_run_timed_warmup_lasts_at_least_min_seconds(frames):
    import time

    run = run_timed(lambda f: time.sleep(0.005), frames, warmup=1, warmup_min_s=0.1, iterations=2,
                    log=lambda _: None)
    assert run.warmup_calls >= 15  # 0.1 s of 5 ms calls, not just the 1 call asked for
    assert run.summary()["warmup_calls"] == run.warmup_calls


def test_run_timed_seconds_bound(frames):
    run = run_timed(lambda f: None, frames, warmup=0, seconds=0.05, log=lambda _: None)
    assert run.wall_s >= 0.05 and len(run.ms) > 0


def test_run_timed_rejects_both_bounds(frames):
    with pytest.raises(ValueError):
        run_timed(lambda f: None, frames, iterations=1, seconds=1)


@pytest.fixture(scope="session")
def ee_vis(tmp_path_factory):
    if shutil.which("gcc") is None:
        pytest.skip("no gcc")
    build = tmp_path_factory.mktemp("native")
    exe = build / "ee_vis"
    src = [NATIVE / "ee_vis.c", NATIVE / "vendor/electric-eye/auto_vis.c", NATIVE / "vendor/electric-eye/img_stats.c"]
    subprocess.run(["gcc", "-std=gnu99", "-O2", "-fopenmp", f"-I{NATIVE / 'vendor/electric-eye'}", "-o", str(exe),
                    *map(str, src), "-lm"], check=True)
    return exe


def test_ee_vis_corrects_and_still_differs(ee_vis, frames, tmp_path):
    video = eeye.enhance(frames, tmp_path, still=False, ee_vis=ee_vis)
    still = eeye.enhance(frames, tmp_path, still=True, ee_vis=ee_vis)
    assert len(video) == len(frames) and video[0].shape == frames[0].shape
    assert not np.array_equal(video[0], frames[0])
    # The first frame of a video is a fresh start, as every still is; later frames carry smoothing.
    assert np.array_equal(video[0], still[0])
    assert any(not np.array_equal(v, s) for v, s in zip(video[1:], still[1:]))


def test_ee_vis_is_deterministic_across_threads(ee_vis, frames, tmp_path):
    one = eeye.enhance(frames, tmp_path, still=False, ee_vis=ee_vis, threads=1)
    four = eeye.enhance(frames, tmp_path, still=False, ee_vis=ee_vis, threads=4)
    assert all(np.array_equal(a, b) for a, b in zip(one, four))


def test_ee_vis_warmup_lasts_at_least_min_seconds(ee_vis, frames, tmp_path):
    yuv = tmp_path / "in.yuv"
    eeye.write_yuv(frames, yuv)
    h, w = frames[0].shape[:2]
    s = eeye.run_ee_vis(ee_vis, yuv, (w, h), still=False, threads=1, warmup=1, warmup_min_s=0.2,
                        iterations=3, seconds=None, fps=30, csv=None, log=lambda _: None)
    assert s["warmup_calls"] > 1 and s["warmup_min_s"] == 0.2 and s["iterations"] == 3


def test_cli_time_writes_complete_run(ee_vis, frames, tmp_path):
    src = tmp_path / "frames"
    src.mkdir()
    for i, f in enumerate(frames):
        cv2.imwrite(str(src / f"{i}.png"), f)
    out = tmp_path / "run"
    rc = cli.main(["time", "--input", str(src), "--out", str(out), "--size", "96x64", "--threads", "2",
                   "--warmup", "2", "--warmup-min-s", "0.05", "--frames", "8", "--method", "clahe",
                   "--method", "eeye",
                   "--ee-vis", str(ee_vis), "--thermal-interval", "0.1",
                   "--cooling", "test-laptop", "--ambient-c", "21.5"])
    assert rc == 0
    assert (out / "DONE").exists() and not (out / "_frames.yuv").exists()
    rec = json.loads((out / "run.json").read_text())
    assert rec["methods_done"] == ["clahe", "eeye"] and len(rec["inputs"]["files"]) == len(frames)
    assert rec["thermal_condition"] == {"cooling": "test-laptop", "ambient_c": 21.5}
    for m in ("clahe", "eeye"):
        s = json.loads((out / m / "summary.json").read_text())
        assert s["iterations"] == 8 and s["width"] == 96 and "thermal" in s
        assert s["warmup_calls"] >= 2 and s["warmup_min_s"] == 0.05
        # Firmware readings around the timed loop, in the same shape from Python and from ee_vis (None/null
        # where vcgencmd is absent, as on a laptop).
        assert set(s["firmware"]) == {"start", "end"}
        assert set(s["firmware"]["start"]) == {"arm_mhz", "throttled"}
        rows = (out / m / "per_frame.csv").read_text().splitlines()
        assert rows[0] == "iter,frame,ms,t_s" and len(rows) == 9
        assert (out / m / "thermal.csv").exists()
    assert "clahe: done" in (out / "run.log").read_text()


def test_cli_refuses_nonempty_out(tmp_path, frames):
    (tmp_path / "x").write_text("keep me")
    assert cli.main(["time", "--input", str(tmp_path), "--out", str(tmp_path), "--method", "raw",
                     "--cooling", "x"]) == 2
    assert (tmp_path / "x").read_text() == "keep me"


def test_cli_no_frames_is_an_error(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert cli.main(["time", "--input", str(empty), "--out", str(tmp_path / "o"), "--method", "raw",
                     "--cooling", "x"]) == 1
