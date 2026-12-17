"""A once-a-second sampler of what decides sustained speed on a Pi: SoC temperature, ARM clock, the firmware's
throttle flags and whole-machine CPU use. It runs in a background thread during each timed run.

Linux only; on other systems each reading is None. Written for uie_bench, modelled on electric-eye's
bench/rov/psample.py.
"""
from __future__ import annotations

import glob
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text()
    except OSError:
        return None


def soc_temp_c() -> float | None:
    """The CPU/SoC thermal zone if one is labelled so, else the first zone."""
    first = None
    for zone in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        raw = _read(zone + "/temp")
        if raw is None:
            continue
        c = int(raw) / 1000.0
        kind = (_read(zone + "/type") or "").lower()
        if "cpu" in kind or "soc" in kind or "x86_pkg" in kind:
            return c
        if first is None:
            first = c
    return first


def cpu_mhz() -> float | None:
    raw = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
    return int(raw) / 1000.0 if raw else None


def throttled_flags() -> int | None:
    """The Pi firmware's get_throttled word from sysfs, or None where the kernel does not show it."""
    for p in glob.glob("/sys/devices/platform/soc*/*firmware*/get_throttled"):
        raw = _read(p)
        if raw:
            try:
                return int(raw.strip(), 16)
            except ValueError:
                pass
    return None


def vcgencmd_throttled() -> int | None:
    """`vcgencmd get_throttled` once. Used at the start and end of a run, not per sample, so as not to spawn a
    process a second during timing."""
    try:
        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5).stdout
        return int(out.strip().split("=")[1], 16)
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return None


def vcgencmd_arm_mhz() -> float | None:
    """The ARM clock the firmware is actually running (`vcgencmd measure_clock arm`). scaling_cur_freq is only what
    the kernel asked for, and the firmware lowers the clock below that when it throttles."""
    try:
        out = subprocess.run(["vcgencmd", "measure_clock", "arm"], capture_output=True, text=True, timeout=5).stdout
        return int(out.strip().split("=")[1]) / 1e6
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return None


def firmware_reading() -> dict:
    """One reading of the firmware's actual ARM clock and throttle word: None for each where vcgencmd is absent.
    Taken right after warm-up and right after the timed loop, so even a 1-second run says what clock it ran at."""
    return {"arm_mhz": vcgencmd_arm_mhz(), "throttled": vcgencmd_throttled()}


def _machine_ticks() -> tuple[int, int] | None:
    raw = _read("/proc/stat")
    if not raw:
        return None
    v = [int(x) for x in raw.split("\n", 1)[0].split()[1:]]
    return sum(v[:8]), v[3] + (v[4] if len(v) > 4 else 0)


@dataclass
class Sample:
    t_s: float
    temp_c: float | None
    mhz: float | None
    throttled: int | None
    machine_cpu_pct: float | None
    arm_mhz: float | None = None  # firmware's actual clock, when vcgencmd was polled for this sample


@dataclass
class Sampler:
    """Samples every `interval` s into `csv_path` (line-buffered) until stopped.

    Every `vc_interval` s (0: never) it also asks the firmware, through vcgencmd, for the actual ARM clock and the
    throttle flags. The kernel on the Pi 4 does not expose the flags in sysfs, and spawning vcgencmd every second
    would add load to what is being timed.
    """

    csv_path: Path
    interval: float = 1.0
    vc_interval: float = 5.0
    samples: list[Sample] = field(default_factory=list)
    _last_vc: float = -1e9
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None

    @property
    def latest(self) -> Sample | None:
        return self.samples[-1] if self.samples else None

    def start(self) -> Sampler:
        self._thread = threading.Thread(target=self._run, name="thermal", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join()

    def _run(self) -> None:
        with open(self.csv_path, "w", buffering=1) as f:
            f.write("t_s,temp_c,cpu_mhz,arm_mhz,throttled,machine_cpu_pct\n")
            t0 = time.monotonic()
            prev = _machine_ticks()
            next_t = t0
            while True:
                s = self._take(time.monotonic() - t0, prev)
                prev = _machine_ticks()
                self.samples.append(s)
                f.write(
                    f"{s.t_s:.2f},{_fmt(s.temp_c, 1)},{_fmt(s.mhz, 0)},{_fmt(s.arm_mhz, 0)},"
                    f"{'' if s.throttled is None else hex(s.throttled)},{_fmt(s.machine_cpu_pct, 1)}\n"
                )
                next_t += self.interval
                if self._stop.wait(max(0.0, next_t - time.monotonic())):
                    break

    def _take(self, t: float, prev: tuple[int, int] | None) -> Sample:
        cur = _machine_ticks()
        pct = None
        if prev and cur and cur[0] > prev[0]:
            total = cur[0] - prev[0]
            pct = 100.0 * (total - (cur[1] - prev[1])) / total
        flags, arm = throttled_flags(), None
        if self.vc_interval > 0 and t - self._last_vc >= self.vc_interval:
            self._last_vc = t
            arm = vcgencmd_arm_mhz()
            if flags is None:
                flags = vcgencmd_throttled()
        return Sample(t, soc_temp_c(), cpu_mhz(), flags, pct, arm)

    def summary(self) -> dict:
        def stat(vals: list[float]) -> dict | None:
            return {"mean": round(sum(vals) / len(vals), 2), "min": round(min(vals), 2),
                    "max": round(max(vals), 2)} if vals else None

        flags = 0
        seen = False
        for s in self.samples:
            if s.throttled is not None:
                flags |= s.throttled
                seen = True
        return {
            "samples": len(self.samples),
            "temp_c": stat([s.temp_c for s in self.samples if s.temp_c is not None]),
            "cpu_mhz": stat([s.mhz for s in self.samples if s.mhz is not None]),
            "arm_mhz_actual": stat([s.arm_mhz for s in self.samples if s.arm_mhz is not None]),
            "machine_cpu_pct": stat([s.machine_cpu_pct for s in self.samples if s.machine_cpu_pct is not None]),
            # Bits 0-3 of the firmware word: under-voltage, ARM frequency capped, throttled, soft temperature
            # limit, at some sample of this run. None where sysfs does not expose the word.
            "throttled_now_bits": (flags & 0xF) if seen else None,
        }


def _fmt(v: float | None, digits: int) -> str:
    return "" if v is None else f"{v:.{digits}f}"


def wait_cool(target_c: float, max_s: float, log) -> float | None:
    """Wait until the SoC is at or below `target_c`, at most `max_s` seconds. Returns the temperature reached."""
    t0 = time.monotonic()
    last_log = -1e9
    while True:
        t = soc_temp_c()
        if t is None or t <= target_c:
            return t
        el = time.monotonic() - t0
        if el >= max_s:
            log(f"cooldown: still {t:.1f} C after {max_s:.0f} s, going on")
            return t
        if el - last_log >= 10:
            log(f"cooldown: {t:.1f} C, waiting for {target_c:.1f} C ({el:.0f}/{max_s:.0f} s)")
            last_log = el
        time.sleep(2)
