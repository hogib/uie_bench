"""What a run needs recorded to be repeatable: the machine, the software, the code and the inputs."""
from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text().replace("\0", "").strip()
    except OSError:
        return None


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def code_version() -> dict:
    status = _git("status", "--porcelain")
    return {"commit": _git("rev-parse", "HEAD"), "dirty": bool(status), "dirty_files": status.splitlines() if status else []}


def machine() -> dict:
    os_release = _read("/etc/os-release") or ""
    m = re.search(r'^PRETTY_NAME="?([^"\n]*)"?', os_release, re.M)
    cpu = "/sys/devices/system/cpu/cpu0/cpufreq/"
    return {
        "hostname": platform.node(),
        "model": _read("/proc/device-tree/model"),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "os": m.group(1) if m else platform.platform(),
        "cpus": os.cpu_count(),
        "governor": _read(cpu + "scaling_governor"),
        "max_khz": _read(cpu + "scaling_max_freq"),
        "load_avg": _read("/proc/loadavg"),
        "users_logged_in": _users(),
    }


def _users() -> int | None:
    try:
        out = subprocess.run(["who"], capture_output=True, text=True, timeout=5).stdout
        return len([ln for ln in out.splitlines() if ln.strip()])
    except (OSError, subprocess.SubprocessError):
        return None


def software() -> dict:
    info = cv2.getBuildInformation()
    feats = re.search(r"CPU/HW features:\s*\n\s*Baseline:\s*([^\n]*)", info)
    return {
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "opencv_cpu_baseline": feats.group(1).strip() if feats else None,
        "opencv_threads": cv2.getNumThreads(),
        "env": {k: v for k, v in os.environ.items() if k.startswith(("OMP_", "OPENCV_", "OPENBLAS_", "MKL_"))},
    }


def native_build(ee_vis: Path) -> dict | None:
    build = ee_vis.parent / "BUILD"
    if not ee_vis.exists():
        return None
    from .frames import sha256_file

    return {"path": str(ee_vis), "sha256": sha256_file(ee_vis), "build": _read(str(build))}
