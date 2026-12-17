"""eeye's correction through the native runner (native/ee_vis), which follows the same timing protocol in C."""
from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from .frames import from_yuv422, to_yuv422

REPO = Path(__file__).resolve().parents[2]
DEFAULT_EE_VIS = REPO / "native" / "build" / "ee_vis"


def write_yuv(frames: Sequence[np.ndarray], path: Path) -> None:
    with open(path, "wb") as f:
        for fr in frames:
            f.write(to_yuv422(fr))


def run_ee_vis(
    ee_vis: Path,
    yuv: Path,
    size: tuple[int, int],
    *,
    still: bool,
    threads: int,
    warmup: int,
    warmup_min_s: float = 0.0,
    iterations: int | None,
    seconds: float | None,
    fps: float,
    csv: Path | None,
    out_yuv: Path | None = None,
    log: Callable[[str], None] = print,
) -> dict:
    """Runs ee_vis and returns its summary. Its progress lines are passed to `log` as they come."""
    if not os.access(ee_vis, os.X_OK):
        raise FileNotFoundError(f"{ee_vis} is not built: make -C native")
    w, h = size
    cmd = [str(ee_vis), "-s", f"{w}x{h}", "-r", str(fps), "--warmup", str(warmup),
           "--warmup-s", str(warmup_min_s)]
    if still:
        cmd.append("--still")
    if seconds is not None:
        cmd += ["--seconds", str(seconds)]
    elif iterations is not None:
        cmd += ["--frames", str(iterations)]
    if csv is not None:
        cmd += ["--csv", str(csv)]
    cmd.append(str(yuv))
    if out_yuv is not None:
        cmd.append(str(out_yuv))
    env = dict(os.environ, OMP_NUM_THREADS=str(threads))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    assert proc.stderr is not None and proc.stdout is not None
    for line in proc.stderr:
        log(line.rstrip())
    out = proc.stdout.read()
    if proc.wait() != 0:
        raise RuntimeError(f"ee_vis failed with status {proc.returncode}")
    summary = json.loads(out.strip().splitlines()[-1])
    summary["command"] = cmd
    return summary


def enhance(frames: Sequence[np.ndarray], workdir: Path, *, still: bool, ee_vis: Path = DEFAULT_EE_VIS,
            fps: float = 30, threads: int = 1) -> list[np.ndarray]:
    """The corrected frames (BGR), for quality scoring. One pass, no warmup, so the output is a fresh run's."""
    h, w = frames[0].shape[:2]
    src, dst = workdir / "ee_in.yuv", workdir / "ee_out.yuv"
    write_yuv(frames, src)
    run_ee_vis(ee_vis, src, (w, h), still=still, threads=threads, warmup=0, iterations=len(frames),
               seconds=None, fps=fps, csv=None, out_yuv=dst, log=lambda _: None)
    data = dst.read_bytes()
    size = w * h * 2
    return [from_yuv422(data[i * size:(i + 1) * size], w, h) for i in range(len(frames))]
