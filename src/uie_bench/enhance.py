"""A method applied to a whole image sequence, written to disk under the same file names, for VO runs.

Every frame of the sequence goes through the method in order, in one pass, so a method with state across frames
(eeye's temporal smoothing) sees the sequence as a camera would deliver it. Greyscale input is written back as
greyscale PNG (lossless), so the VO front end reads the method's output and nothing else.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import cv2

from . import methods
from .eeye import DEFAULT_EE_VIS, run_ee_vis
from .frames import IMAGE_EXTS, from_yuv422, to_yuv422


def list_images(folder: Path, max_frames: int | None = None) -> list[Path]:
    files = sorted(f for f in folder.iterdir() if f.suffix.lower() in IMAGE_EXTS)
    return files[:max_frames] if max_frames else files


def _read(path: Path):
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"cannot read image {path}")
    return img


def _write(path: Path, bgr, gray: bool) -> None:
    img = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if gray else bgr
    if not cv2.imwrite(str(path), img):
        raise OSError(f"cannot write {path}")


def enhance_sequence(files: list[Path], dst: Path, method: str, *, fps: float, threads: int = 1,
                     ee_vis: Path = DEFAULT_EE_VIS, log: Callable[[str], None] = print,
                     log_every: int = 500) -> int:
    """Writes `method`(each file) to dst/<stem>.png and returns the number of frames written."""
    if not files:
        raise ValueError("no input images")
    first = cv2.imread(str(files[0]), cv2.IMREAD_UNCHANGED)
    if first is None:
        raise ValueError(f"cannot read image {files[0]}")
    gray = first.ndim == 2
    h, w = first.shape[:2]
    names = [dst / (f.stem + ".png") for f in files]

    if method not in methods.NATIVE:
        fn = methods.make(method, threads)
        for i, (src, out) in enumerate(zip(files, names)):
            _write(out, fn(_read(src)), gray)
            if (i + 1) % log_every == 0:
                log(f"{method}: {i + 1}/{len(files)} frames")
        return len(files)

    # eeye: the whole sequence in one ee_vis pass (no warm-up), so its state runs from the first frame on.
    yuv_in, yuv_out = dst / "ee_in.yuv.tmp", dst / "ee_out.yuv.tmp"
    try:
        with open(yuv_in, "wb") as f:
            for src in files:
                img = _read(src)
                if img.shape[:2] != (h, w):
                    raise ValueError(f"{src} is {img.shape[1]}x{img.shape[0]}, the sequence is {w}x{h}")
                f.write(to_yuv422(img))
        run_ee_vis(ee_vis, yuv_in, (w, h), still=method == "eeye-still", threads=threads, warmup=0,
                   iterations=len(files), seconds=None, fps=fps, csv=None, out_yuv=yuv_out, log=log)
        size = w * h * 2
        if yuv_out.stat().st_size != size * len(files):
            raise RuntimeError(f"ee_vis wrote {yuv_out.stat().st_size} bytes, expected {size * len(files)}")
        with open(yuv_out, "rb") as f:
            for i, out in enumerate(names):
                _write(out, from_yuv422(f.read(size), w, h), gray)
                if (i + 1) % log_every == 0:
                    log(f"{method}: {i + 1}/{len(files)} frames written")
    finally:
        yuv_in.unlink(missing_ok=True)
        yuv_out.unlink(missing_ok=True)
    return len(files)
