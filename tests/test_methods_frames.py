import cv2
import numpy as np
import pytest

from uie_bench import methods
from uie_bench.frames import from_yuv422, load_frames, parse_size, to_yuv422


@pytest.mark.parametrize("name", list(methods.FACTORIES))
def test_method_keeps_shape_and_type(name, frames):
    out = methods.make(name)(frames[0])
    assert out.shape == frames[0].shape and out.dtype == np.uint8


def test_raw_is_a_copy(frames):
    out = methods.make("raw")(frames[0])
    assert np.array_equal(out, frames[0]) and out is not frames[0]


def test_enhancers_change_a_cast_frame(frames):
    for name in ("he", "clahe", "grayworld", "grayworld-clahe"):
        assert not np.array_equal(methods.make(name)(frames[0]), frames[0]), name


def test_unknown_method():
    with pytest.raises(ValueError):
        methods.make("nope")


def test_parse_size():
    assert parse_size("1280x720") == (1280, 720)
    for bad in ("1281x720", "abc", "0x2"):
        with pytest.raises(ValueError):
            parse_size(bad)


def test_yuv422_round_trip_is_close(frames):
    f = frames[1]
    buf = to_yuv422(f)
    h, w = f.shape[:2]
    assert len(buf) == w * h * 2
    back = from_yuv422(buf, w, h)
    # Luma is exact up to rounding; chroma is averaged over pixel pairs.
    assert np.abs(back.astype(int) - f.astype(int)).mean() < 3


def test_load_frames_from_folder(tmp_path, frames):
    for i, f in enumerate(frames):
        cv2.imwrite(str(tmp_path / f"{i:02d}.png"), f)
    (tmp_path / "notes.txt").write_text("not an image")
    got, files = load_frames(tmp_path, (48, 32), max_frames=4)
    assert len(got) == 4 and [p.name for p in files] == ["00.png", "01.png", "02.png", "03.png"]
    assert got[0].shape == (32, 48, 3)


def test_load_frames_empty_folder(tmp_path):
    got, files = load_frames(tmp_path, (48, 32), max_frames=4)
    assert got == [] and files == []
