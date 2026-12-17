"""Loading frames into memory, and eeye's frame format.

Timing never includes file I/O: every method gets the same frames, decoded and resized once, held in memory.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")


def parse_size(text: str) -> tuple[int, int]:
    """'1280x720' -> (1280, 720). Both even, as eeye's 4:2:2 format needs."""
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise ValueError(f"size {text!r} is not WxH") from None
    if w <= 0 or h <= 0 or w % 2 or h % 2:
        raise ValueError(f"size {text!r} must be positive and even")
    return w, h


def _fit(bgr: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    w, h = size
    if bgr.shape[1] == w and bgr.shape[0] == h:
        return np.ascontiguousarray(bgr)
    return cv2.resize(bgr, (w, h), interpolation=cv2.INTER_AREA)


def load_frames(path: str | Path, size: tuple[int, int], max_frames: int) -> tuple[list[np.ndarray], list[Path]]:
    """BGR uint8 frames at `size` from a folder of images (sorted by name) or a video file.

    Returns the frames and the files they came from (for hashing into the run record).
    """
    p = Path(path)
    frames: list[np.ndarray] = []
    if p.is_dir():
        files = sorted(f for f in p.iterdir() if f.suffix.lower() in IMAGE_EXTS)[:max_frames]
        for f in files:
            img = cv2.imread(str(f), cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError(f"cannot read image {f}")
            frames.append(_fit(img, size))
        return frames, files
    cap = cv2.VideoCapture(str(p))
    if not cap.isOpened():
        raise ValueError(f"cannot open {p} as a video or a folder of images")
    try:
        while len(frames) < max_frames:
            ok, img = cap.read()
            if not ok:
                break
            frames.append(_fit(img, size))
    finally:
        cap.release()
    return frames, [p]


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def to_yuv422(bgr: np.ndarray) -> bytes:
    """BGR -> planar full-range YUV 4:2:2 (JFIF matrix, ffmpeg's yuvj422p), the format eeye holds a frame in.

    Chroma is the rounded mean of each horizontal pixel pair.
    """
    if bgr.shape[1] % 2:
        raise ValueError("width must be even for 4:2:2")
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
    cr = ycc[:, :, 1].astype(np.uint16)
    cb = ycc[:, :, 2].astype(np.uint16)
    u = ((cb[:, 0::2] + cb[:, 1::2] + 1) // 2).astype(np.uint8)
    v = ((cr[:, 0::2] + cr[:, 1::2] + 1) // 2).astype(np.uint8)
    return ycc[:, :, 0].tobytes() + u.tobytes() + v.tobytes()


def from_yuv422(buf: bytes, w: int, h: int) -> np.ndarray:
    """Planar full-range YUV 4:2:2 -> BGR; chroma repeated over each pixel pair."""
    n = w * h
    y = np.frombuffer(buf, np.uint8, n, 0).reshape(h, w)
    u = np.frombuffer(buf, np.uint8, n // 2, n).reshape(h, w // 2)
    v = np.frombuffer(buf, np.uint8, n // 2, n + n // 2).reshape(h, w // 2)
    ycc = np.dstack([y, np.repeat(v, 2, axis=1), np.repeat(u, 2, axis=1)])
    return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2BGR)
