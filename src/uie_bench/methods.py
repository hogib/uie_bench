"""The classical enhancers timed in Python: each is OpenCV's compiled code on a BGR frame.

The Python call overhead is a few microseconds against milliseconds of work at 720p. Each method's colour-space
conversions are part of the method and part of its time. State (a CLAHE object) is built once, outside the timed call,
as a deployed program would hold it.

eeye's correction is not here. It runs in C on its own YUV 4:2:2 format (native/ee_vis), and the harness calls it
through `uie_bench.eeye`.
"""
from __future__ import annotations

from collections.abc import Callable

import cv2
import numpy as np

Method = Callable[[np.ndarray], np.ndarray]


def _raw() -> Method:
    # The reference: a copy, so the "do nothing" entry pays for one frame of memory traffic.
    return lambda bgr: bgr.copy()


def _raw_resized(n: int) -> Method:
    # The reference for a learned NAME@N: the frame squeezed to NxN and back with the same interpolation and nothing
    # else, so the blur the round trip adds (which by itself lowers the warping error) is not credited to the model.
    def raw_resized(bgr: np.ndarray) -> np.ndarray:
        h, w = bgr.shape[:2]
        small = cv2.resize(bgr, (n, n), interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)

    return raw_resized


def _he() -> Method:
    def he(bgr: np.ndarray) -> np.ndarray:
        ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
        ycc[:, :, 0] = cv2.equalizeHist(ycc[:, :, 0])
        return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2BGR)

    return he


def _clahe(clip: float = 2.0, tiles: tuple[int, int] = (8, 8)) -> Method:
    eq = cv2.createCLAHE(clipLimit=clip, tileGridSize=tiles)

    def clahe(bgr: np.ndarray) -> np.ndarray:
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
        lab[:, :, 0] = eq.apply(lab[:, :, 0])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    return clahe


def _grayworld() -> Method:
    wb = cv2.xphoto.createGrayworldWB()
    return lambda bgr: wb.balanceWhite(bgr)


def _grayworld_clahe() -> Method:
    gw, cl = _grayworld(), _clahe()
    return lambda bgr: cl(gw(bgr))


FACTORIES: dict[str, Callable[[], Method]] = {
    "raw": _raw,
    "raw@256": lambda: _raw_resized(256),
    "he": _he,
    "clahe": _clahe,
    "grayworld": _grayworld,
    "grayworld-clahe": _grayworld_clahe,
}

# Methods run by the native runner, not in Python.
NATIVE = ("eeye", "eeye-still")

ALL = tuple(FACTORIES) + NATIVE


def make(name: str, threads: int = 1) -> Method:
    """A classical method by name, or a learned one (an exported model in models/, see uie_bench.learned)."""
    if name in FACTORIES:
        return FACTORIES[name]()
    if name in NATIVE:
        raise ValueError(f"{name} runs natively (uie_bench.eeye), not as a Python method")
    from . import learned

    try:
        return learned.make(name, threads)
    except ValueError as e:
        raise ValueError(f"unknown method {name!r}: not classical ({', '.join(FACTORIES)}) and {e}") from None


def check(name: str) -> str:
    """argparse type: the name, if it is classical, native, or an exported model."""
    if name in ALL:
        return name
    from . import learned

    model, _ = learned.parse(name)
    if model not in learned.available():
        raise ValueError(f"{name!r}: not one of {', '.join(ALL)}, and no exported model {model!r} in "
                         f"{learned.MODELS} (have: {', '.join(learned.available()) or 'none'})")
    return name
