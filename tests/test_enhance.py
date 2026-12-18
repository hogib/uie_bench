import os

import cv2
import numpy as np
import pytest

from uie_bench import methods
from uie_bench.cli import main
from uie_bench.eeye import DEFAULT_EE_VIS
from uie_bench.eeye import enhance as ee_enhance
from uie_bench.enhance import enhance_sequence, list_images


def _gray_sequence(folder, n=6, size=(64, 48)):
    rng = np.random.default_rng(0)
    folder.mkdir()
    base = rng.integers(40, 120, size[::-1], dtype=np.uint8)
    for i in range(n):
        img = np.roll(base, i, axis=1)
        cv2.imwrite(str(folder / f"frame{i:06d}.png"), img)
    return list_images(folder)


def test_classical_keeps_names_and_greyscale(tmp_path):
    files = _gray_sequence(tmp_path / "in")
    dst = tmp_path / "out"
    dst.mkdir()
    assert enhance_sequence(files, dst, "he", fps=20, log=lambda _: None) == len(files)
    out = sorted(p.name for p in dst.iterdir())
    assert out == [f.name for f in files]
    he = methods.make("he")
    for f in files:
        got = cv2.imread(str(dst / f.name), cv2.IMREAD_UNCHANGED)
        assert got.ndim == 2
        want = cv2.cvtColor(he(cv2.imread(str(f), cv2.IMREAD_COLOR)), cv2.COLOR_BGR2GRAY)
        assert np.array_equal(got, want)


@pytest.mark.skipif(not os.access(DEFAULT_EE_VIS, os.X_OK), reason="native/build/ee_vis not built")
def test_eeye_sequence_matches_in_memory_pass(tmp_path):
    files = _gray_sequence(tmp_path / "in")
    dst = tmp_path / "out"
    dst.mkdir()
    enhance_sequence(files, dst, "eeye", fps=20, log=lambda _: None)
    assert sorted(p.name for p in dst.iterdir()) == [f.name for f in files]  # temp YUVs removed
    work = tmp_path / "work"
    work.mkdir()
    ref = ee_enhance([cv2.imread(str(f), cv2.IMREAD_COLOR) for f in files], work, still=False, fps=20)
    for f, r in zip(files, ref):
        got = cv2.imread(str(dst / f.name), cv2.IMREAD_UNCHANGED)
        assert np.array_equal(got, cv2.cvtColor(r, cv2.COLOR_BGR2GRAY))


def test_cli_refuses_nonempty_out_and_marks_done(tmp_path):
    _gray_sequence(tmp_path / "in")
    out = tmp_path / "run"
    assert main(["enhance", "--input", str(tmp_path / "in"), "--out", str(out), "--method", "clahe",
                 "--fps", "20", "--max-frames", "4"]) == 0
    assert (out / "DONE").exists() and len(list((out / "images").iterdir())) == 4
    assert not (out / "images.tmp").exists()
    assert main(["enhance", "--input", str(tmp_path / "in"), "--out", str(out), "--method", "clahe",
                 "--fps", "20"]) == 2
