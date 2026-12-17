import csv

import cv2
import numpy as np

from uie_bench import cli, quality


def _textured_pan(n=6, h=72, w=128, step=2):
    """A smooth random texture panning right by `step` pixels a frame: true flow is known and occlusion-free."""
    rng = np.random.default_rng(1)
    big = cv2.GaussianBlur(rng.uniform(0, 255, (h, w + n * step, 3)).astype(np.float32), (0, 0), 3)
    big = cv2.normalize(big, None, 30, 220, cv2.NORM_MINMAX)
    return [np.clip(big[:, (n - k) * step:(n - k) * step + w], 0, 255).astype(np.uint8) for k in range(n)]


def test_static_clip_scores_zero_and_flicker_does_not():
    f = np.full((48, 64, 3), 120, np.uint8)
    f[10:30, 20:40] = 200
    raw = [f.copy() for _ in range(5)]
    corr = quality.correspondences(raw)
    assert np.allclose(quality.pair_errors(raw, corr), 0)
    flicker = [cv2.convertScaleAbs(x, alpha=1.0 + 0.2 * (k % 2)) for k, x in enumerate(raw)]
    assert (quality.pair_errors(flicker, corr) > 1e-3).all()


def test_pan_is_followed_by_the_flow():
    raw = _textured_pan()
    corr = quality.correspondences(raw)
    assert quality.mask_fraction(corr) > 0.8
    assert np.nanmean(quality.pair_errors(raw, corr)) < 2e-3
    # A global gain that alternates frame to frame is what the metric exists to catch.
    flicker = [cv2.convertScaleAbs(x, alpha=1.0 + 0.15 * (k % 2)) for k, x in enumerate(raw)]
    assert np.nanmean(quality.pair_errors(flicker, corr)) > 10 * np.nanmean(quality.pair_errors(raw, corr))


def test_pair_errors_needs_one_more_frame_than_pairs():
    raw = _textured_pan(n=3)
    corr = quality.correspondences(raw)
    try:
        quality.pair_errors(raw[:2], corr)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_cli_warp_writes_complete_run(tmp_path):
    clip = tmp_path / "clip"
    clip.mkdir()
    for k, f in enumerate(_textured_pan(n=5)):
        cv2.imwrite(str(clip / f"{k:03d}.png"), f)
    out = tmp_path / "out"
    rc = cli.main(["warp", "--input", str(clip), "--out", str(out), "--size", "128x72",
                   "--method", "raw", "--method", "clahe", "--threads", "1"])
    assert rc == 0
    assert (out / "DONE").exists() and (out / "run.json").exists()
    rows = list(csv.DictReader(open(out / "warp.csv")))
    assert [r["method"] for r in rows] == ["raw", "clahe"]
    assert rows[0]["e_warp"] == rows[0]["e_warp_raw"]
    assert (out / "frames" / "clip" / "clahe.jpg").exists()
    assert len(list(csv.DictReader(open(out / "per_pair.csv")))) == 2 * 4
