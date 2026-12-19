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


# Sharma, Wu, Dalal 2005, Color Res. Appl. 30(1):21-30, Table 1: L1 a1 b1, L2 a2 b2, CIEDE2000. Pairs 1-24 exercise
# the implementation errors the paper lists (signed hue and chroma differences, hue angles near 180 degrees, mean
# hue); 25-34 are the CIE worked examples.
SHARMA_2005_TABLE_1 = """
50.0000 2.6772 -79.7751 50.0000 0.0000 -82.7485 2.0425
50.0000 3.1571 -77.2803 50.0000 0.0000 -82.7485 2.8615
50.0000 2.8361 -74.0200 50.0000 0.0000 -82.7485 3.4412
50.0000 -1.3802 -84.2814 50.0000 0.0000 -82.7485 1.0000
50.0000 -1.1848 -84.8006 50.0000 0.0000 -82.7485 1.0000
50.0000 -0.9009 -85.5211 50.0000 0.0000 -82.7485 1.0000
50.0000 0.0000 0.0000 50.0000 -1.0000 2.0000 2.3669
50.0000 -1.0000 2.0000 50.0000 0.0000 0.0000 2.3669
50.0000 2.4900 -0.0010 50.0000 -2.4900 0.0009 7.1792
50.0000 2.4900 -0.0010 50.0000 -2.4900 0.0010 7.1792
50.0000 2.4900 -0.0010 50.0000 -2.4900 0.0011 7.2195
50.0000 2.4900 -0.0010 50.0000 -2.4900 0.0012 7.2195
50.0000 -0.0010 2.4900 50.0000 0.0009 -2.4900 4.8045
50.0000 -0.0010 2.4900 50.0000 0.0010 -2.4900 4.8045
50.0000 -0.0010 2.4900 50.0000 0.0011 -2.4900 4.7461
50.0000 2.5000 0.0000 50.0000 0.0000 -2.5000 4.3065
50.0000 2.5000 0.0000 73.0000 25.0000 -18.0000 27.1492
50.0000 2.5000 0.0000 61.0000 -5.0000 29.0000 22.8977
50.0000 2.5000 0.0000 56.0000 -27.0000 -3.0000 31.9030
50.0000 2.5000 0.0000 58.0000 24.0000 15.0000 19.4535
50.0000 2.5000 0.0000 50.0000 3.1736 0.5854 1.0000
50.0000 2.5000 0.0000 50.0000 3.2972 0.0000 1.0000
50.0000 2.5000 0.0000 50.0000 1.8634 0.5757 1.0000
50.0000 2.5000 0.0000 50.0000 3.2592 0.3350 1.0000
60.2574 -34.0099 36.2677 60.4626 -34.1751 39.4387 1.2644
63.0109 -31.0961 -5.8663 62.8187 -29.7946 -4.0864 1.2630
61.2901 3.7196 -5.3901 61.4292 2.2480 -4.9620 1.8731
35.0831 -44.1164 3.7933 35.0232 -40.0716 1.5901 1.8645
22.7233 20.0904 -46.6940 23.0331 14.9730 -42.5619 2.0373
36.4612 47.8580 18.3852 36.2715 50.5065 21.2231 1.4146
90.8027 -2.0831 1.4410 91.1528 -1.6435 0.0447 1.4441
90.9257 -0.5406 -0.9208 88.6381 -0.8985 -0.7239 1.5381
6.7747 -0.2908 -2.4247 5.8714 -0.0985 -2.2286 0.6377
2.0776 0.0795 -1.1350 0.9033 -0.0636 -0.5514 0.9082
"""


def test_ciede2000_reproduces_sharma_2005_table_1():
    # fullref.ciede2000 converts to Lab and calls this function; the table checks the colour-difference step.
    from skimage.color import deltaE_ciede2000

    t = np.array([[float(x) for x in line.split()] for line in SHARMA_2005_TABLE_1.split("\n") if line.strip()])
    assert t.shape == (34, 7)
    d12 = deltaE_ciede2000(t[:, 0:3], t[:, 3:6])
    d21 = deltaE_ciede2000(t[:, 3:6], t[:, 0:3])
    np.testing.assert_allclose(d12, t[:, 6], atol=5e-5 + 1e-9)  # the table rounds to 4 decimals
    np.testing.assert_allclose(d21, d12, atol=1e-12)  # symmetric, as the formula is
