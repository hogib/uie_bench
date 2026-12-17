"""The timing protocol shared by every method.

- Frames are in memory; methods cycle through them, so file I/O is never timed.
- `warmup` untimed calls first.
- Then either a fixed number of timed calls (one pass over the frames by default) or a time bound (`seconds`).
- Per call: wall time (perf_counter_ns). Over the whole timed loop: wall and process CPU time, so CPU-seconds per frame
  covers every thread the method used.
- A progress line every `log_every` calls and at least every 5 s.

The native runner (ee_vis) follows the same protocol in C.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass
class TimedRun:
    iters: np.ndarray  # timed iteration index
    frame: np.ndarray  # index of the frame used
    ms: np.ndarray  # wall time per call
    t_s: np.ndarray  # end of each call, seconds since the timed loop began
    wall_s: float
    cpu_s: float
    warmup_calls: int = 0

    def summary(self) -> dict:
        n = len(self.ms)
        return {
            "warmup_calls": self.warmup_calls,
            "iterations": n,
            "wall_s": round(self.wall_s, 4),
            "cpu_s": round(self.cpu_s, 4),
            "cpu_s_per_frame": round(self.cpu_s / n, 6),
            "fps": round(n / self.wall_s, 3),
            "ms_mean": round(float(self.ms.mean()), 4),
            "ms_p50": round(float(np.percentile(self.ms, 50, method="nearest")), 4),
            "ms_p95": round(float(np.percentile(self.ms, 95, method="nearest")), 4),
            "ms_p99": round(float(np.percentile(self.ms, 99, method="nearest")), 4),
            "ms_max": round(float(self.ms.max()), 4),
        }

    def write_csv(self, path) -> None:
        with open(path, "w") as f:
            f.write("iter,frame,ms,t_s\n")
            for i, k, m, t in zip(self.iters, self.frame, self.ms, self.t_s):
                f.write(f"{i},{k},{m:.4f},{t:.4f}\n")


def run_timed(
    fn: Callable[[np.ndarray], object],
    frames: Sequence[np.ndarray],
    *,
    warmup: int = 20,
    warmup_min_s: float = 0.0,
    iterations: int | None = None,
    seconds: float | None = None,
    log: Callable[[str], None] = print,
    label: str = "",
    log_every: int = 100,
    status: Callable[[], str] = lambda: "",
    on_start: Callable[[], None] | None = None,
    on_end: Callable[[], None] | None = None,
) -> TimedRun:
    """Warm-up lasts at least `warmup` calls and at least `warmup_min_s` seconds. A call count alone can be over in
    milliseconds, before a governor such as ondemand has raised the clock.

    `on_start` runs after warm-up and before the timed loop, `on_end` right after it. Both are outside the timed
    region; they are where the firmware's clock is read."""
    if not frames:
        raise ValueError("no frames")
    if iterations is not None and seconds is not None:
        raise ValueError("give iterations or seconds, not both")
    if seconds is None and iterations is None:
        iterations = len(frames)
    if (iterations is not None and iterations < 1) or (seconds is not None and seconds <= 0):
        raise ValueError("nothing to time")
    n = len(frames)
    warm_calls = 0
    warm_until = time.perf_counter() + warmup_min_s
    while warm_calls < warmup or time.perf_counter() < warm_until:
        fn(frames[warm_calls % n])
        warm_calls += 1

    iters, frame_ix, ms, ts = [], [], [], []
    if on_start:
        on_start()
    t_start = time.perf_counter_ns()
    cpu_start = time.process_time()
    last_log = t_start
    i = 0
    while True:
        if iterations is not None and i >= iterations:
            break
        if seconds is not None and (time.perf_counter_ns() - t_start) / 1e9 >= seconds:
            break
        k = i % n
        t0 = time.perf_counter_ns()
        fn(frames[k])
        t1 = time.perf_counter_ns()
        iters.append(i)
        frame_ix.append(k)
        ms.append((t1 - t0) / 1e6)
        ts.append((t1 - t_start) / 1e9)
        i += 1
        if i % log_every == 0 or t1 - last_log >= 5_000_000_000:
            el = (t1 - t_start) / 1e9
            rate = i / el
            eta = (seconds - el) if seconds is not None else ((iterations or i) - i) / rate
            log(f"{label}: iter {i}{'/' + str(iterations) if iterations else ''}  last {ms[-1]:.3f} ms  "
                f"{rate:.1f} fps  elapsed {el:.1f} s  eta {max(eta, 0):.1f} s{status()}")
            last_log = t1
    wall = (time.perf_counter_ns() - t_start) / 1e9
    cpu = time.process_time() - cpu_start
    if on_end:
        on_end()
    if i == 0:
        raise RuntimeError("no timed iteration ran")
    return TimedRun(np.array(iters), np.array(frame_ix), np.array(ms), np.array(ts), wall, cpu, warm_calls)
