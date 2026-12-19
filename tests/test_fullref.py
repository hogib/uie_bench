import csv
import math

import cv2
import numpy as np
import pytest
from skimage.color import deltaE_ciede2000, rgb2lab

from uie_bench import cli, fullref
from uie_bench.eeye import DEFAULT_EE_VIS


def _img(h=64, w=80, seed=0):
    rng = np.random.default_rng(seed)
    x = cv2.GaussianBlur(rng.uniform(0, 255, (h, w, 3)).astype(np.float32), (0, 0), 2)
    return np.clip(cv2.normalize(x, None, 20, 230, cv2.NORM_MINMAX), 0, 255).astype(np.uint8)


def test_identical_images_score_perfectly():
    a = _img()
    s = fullref.score(a, a.copy())
    assert s["ssim"] == pytest.approx(1.0)
    assert math.isinf(s["psnr"])
    assert s["ciede2000"] == pytest.approx(0.0, abs=1e-9)


def test_psnr_of_a_uniform_offset():
    a = _img()
    b = a.copy()
    b[a < 250] += 5
    b[a >= 250] -= 5
    assert fullref.psnr_rgb(a, b) == pytest.approx(10 * math.log10(255**2 / 25))


def test_luma_is_bt601_on_bgr():
    g = np.zeros((2, 2, 3), np.uint8)
    g[..., 1] = 255  # green
    r = np.zeros((2, 2, 3), np.uint8)
    r[..., 2] = 255  # red is the last channel in BGR
    assert fullref.luma(g)[0, 0] == pytest.approx(0.587 * 255)
    assert fullref.luma(r)[0, 0] == pytest.approx(0.299 * 255)


def test_ciede2000_reads_bgr_as_bgr():
    a, b = _img(seed=1), _img(seed=2)
    want = np.mean(deltaE_ciede2000(rgb2lab(a[..., ::-1] / 255.0), rgb2lab(b[..., ::-1] / 255.0)))
    assert fullref.ciede2000(a, b) == pytest.approx(want)
    wrong = np.mean(deltaE_ciede2000(rgb2lab(a / 255.0), rgb2lab(b / 255.0)))
    assert abs(want - wrong) > 1e-3  # the test would catch a channel swap


def test_ssim_falls_with_noise_and_is_symmetric():
    a = _img()
    rng = np.random.default_rng(3)
    noisy = [np.clip(a + rng.normal(0, s, a.shape), 0, 255).astype(np.uint8) for s in (3, 15)]
    s1, s2 = (fullref.ssim_luma(a, n) for n in noisy)
    assert 1 > s1 > s2
    assert fullref.ssim_luma(noisy[0], a) == pytest.approx(s1)


def test_size_mismatch_is_refused():
    with pytest.raises(ValueError):
        fullref.score(_img(64, 80), _img(64, 82))


def test_summary_counts_wins_over_raw_per_scene():
    rows = []
    for i, scene in enumerate(["a", "a", "b"]):
        rows.append({"id": str(i), "scene": scene, "method": "raw", "ssim": 0.5, "psnr": 20.0, "ciede2000": 10.0})
        better = i != 2
        rows.append({"id": str(i), "scene": scene, "method": "m", "ssim": 0.6 if better else 0.4,
                     "psnr": 21.0 if better else 19.0, "ciede2000": 9.0 if better else 11.0})
    s = {(r["method"], r["group"]): r for r in fullref.summarise(rows, ["raw", "m"])}
    assert s[("m", "all")]["n"] == 3
    assert s[("m", "all")]["ssim_beats_raw"] == 2
    assert s[("m", "all")]["ciede2000_beats_raw"] == 2
    assert s[("m", "b")]["psnr_beats_raw"] == 0
    assert "ssim_beats_raw" not in s[("raw", "all")]


def test_cli_scores_pairs_and_excludes_mismatches(tmp_path):
    ref_even, ref_odd = _img(48, 64, 4), _img(48, 63, 5)
    deg_even = cv2.addWeighted(ref_even, 0.6, np.full_like(ref_even, (90, 120, 40)), 0.4, 0)
    deg_odd = cv2.addWeighted(ref_odd, 0.6, np.full_like(ref_odd, (90, 120, 40)), 0.4, 0)
    for name, im in [("re", ref_even), ("de", deg_even), ("ro", ref_odd), ("do", deg_odd), ("big", _img(50, 64))]:
        cv2.imwrite(str(tmp_path / f"{name}.png"), im)
    with open(tmp_path / "pairs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerows([["id", "scene", "degraded", "reference"], ["even", "s1", "de.png", "re.png"],
                     ["odd", "s2", "do.png", "ro.png"], ["bad", "s1", "big.png", "re.png"]])
    meths = ["clahe"] + (["eeye-still"] if DEFAULT_EE_VIS.exists() else [])
    args = ["fullref", "--pairs", str(tmp_path / "pairs.csv"), "--out", str(tmp_path / "out"), "--threads", "1"]
    for m in meths:
        args += ["--method", m]
    assert cli.main(args) == 0
    out = tmp_path / "out"
    assert (out / "DONE").exists()
    with open(out / "per_image.csv") as f:
        got = list(csv.DictReader(f))
    assert {(r["id"], r["method"]) for r in got} == {(i, m) for i in ("even", "odd") for m in ["raw"] + meths}
    assert all(0 < float(r["ssim"]) < 1 for r in got)
    odd = [r for r in got if r["id"] == "odd"]
    assert {r["width"] for r in odd} == {"63"}
    import json
    rec = json.loads((out / "run.json").read_text())
    assert [e["id"] for e in rec["excluded"]] == ["bad"]
    with open(out / "summary.csv") as f:
        groups = {(r["method"], r["group"]) for r in csv.DictReader(f)}
    assert ("clahe", "all") in groups and ("clahe", "s2") in groups


def test_cli_saves_images_under_ids_with_a_slash(tmp_path):
    ref = _img(32, 48, 6)
    deg = cv2.addWeighted(ref, 0.6, np.full_like(ref, (90, 120, 40)), 0.4, 0)
    cv2.imwrite(str(tmp_path / "r.png"), ref)
    cv2.imwrite(str(tmp_path / "d.png"), deg)
    with open(tmp_path / "pairs.csv", "w", newline="") as f:
        csv.writer(f).writerows([["id", "scene", "degraded", "reference"], ["Scene-a/7", "Scene-a", "d.png", "r.png"]])
    out = tmp_path / "out"
    assert cli.main(["fullref", "--pairs", str(tmp_path / "pairs.csv"), "--out", str(out), "--threads", "1",
                     "--method", "clahe", "--save-images"]) == 0
    saved = cv2.imread(str(out / "images" / "clahe" / "Scene-a" / "7.png"), cv2.IMREAD_COLOR)
    assert saved is not None and saved.shape == ref.shape
