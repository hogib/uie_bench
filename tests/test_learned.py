import numpy as np
import pytest

from uie_bench import learned, methods

funiegan_only = pytest.mark.skipif("funiegan" not in learned.available(),
                               reason="models/funiegan.onnx not exported (uie_bench.export.funiegan)")


def test_parse():
    assert learned.parse("funiegan") == ("funiegan", None)
    assert learned.parse("funiegan@256") == ("funiegan", 256)
    with pytest.raises(ValueError):
        learned.parse("Fun ie")


@pytest.mark.parametrize("shape", [(64, 96, 3), (70, 100, 3)])  # a multiple of 32, and one needing padding
@funiegan_only
def test_native_resolution_keeps_shape(shape):
    rng = np.random.default_rng(1)
    img = rng.integers(0, 255, shape, dtype=np.uint8)
    out = methods.make("funiegan", threads=2)(img)
    assert out.shape == shape and out.dtype == np.uint8
    assert not np.array_equal(out, img)


@funiegan_only
def test_fixed_size_returns_frame_size():
    img = np.full((72, 128, 3), 90, np.uint8)
    out = methods.make("funiegan@256", threads=1)(img)
    assert out.shape == img.shape


@funiegan_only
def test_threads_do_not_change_output():
    img = np.random.default_rng(2).integers(0, 255, (64, 96, 3), dtype=np.uint8)
    a = methods.make("funiegan", threads=1)(img)
    b = methods.make("funiegan", threads=4)(img)
    assert np.abs(a.astype(int) - b.astype(int)).max() <= 1


@funiegan_only
def test_check_rejects_unknown_model():
    assert methods.check("clahe") == "clahe"
    assert methods.check("funiegan@256") == "funiegan@256"
    with pytest.raises(ValueError):
        methods.check("no-such-model")


@pytest.mark.skipif("mobileie" not in learned.available(), reason="models/mobileie.onnx not exported")
@pytest.mark.parametrize("shape", [(64, 96, 3), (71, 101, 3)])  # no downsampling: any size, no padding
def test_mobileie_keeps_any_shape(shape):
    img = np.random.default_rng(3).integers(0, 255, shape, dtype=np.uint8)
    out = methods.make("mobileie", threads=2)(img)
    assert out.shape == shape and out.dtype == np.uint8 and not np.array_equal(out, img)
